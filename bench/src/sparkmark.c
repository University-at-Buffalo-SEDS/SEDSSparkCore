/* SparkMark: an integer CPU workload written for SparkCore. It exercises the
 * same kinds of work as the well-known embedded CPU benchmarks (pointer
 * chasing through a linked list, small matrix arithmetic, a byte-driven state
 * machine, CRC over the results), but it is original code and its score is
 * only comparable with other SparkMark scores, not with any other benchmark.
 *
 * One iteration starts from the same seed, so its check value is a constant
 * that a CPU with a fault (or a wrong compiler) does not produce. */
#include "sparkcore/bench.h"

#define NODES 64u
#define MAT 12u
#define TEXT 192u

typedef struct {
    uint8_t next; /* index, 0xFF = end */
    int16_t key;
    uint16_t value;
} node_t;

static uint32_t next_random(uint32_t *x)
{
    *x ^= *x << 13;
    *x ^= *x >> 17;
    *x ^= *x << 5;
    return *x;
}

static uint16_t crc16(uint16_t crc, uint32_t value, unsigned bytes)
{
    for (unsigned i = 0; i < bytes; ++i) {
        crc ^= (uint16_t)((value >> (8u * i)) & 0xFFu);
        for (unsigned k = 0; k < 8u; ++k) crc = (crc & 1u) != 0u ? (uint16_t)((crc >> 1) ^ 0xA001u) : (uint16_t)(crc >> 1);
    }
    return crc;
}

/* ---- list: build, sort by key (insertion into a new list), find, reverse */
static uint16_t list_work(uint32_t *rnd, uint16_t crc)
{
    node_t nodes[NODES];
    uint8_t head = 0xFFu;
    for (unsigned i = 0; i < NODES; ++i) {
        nodes[i].key = (int16_t)(next_random(rnd) & 0x3FFFu) - 0x2000;
        nodes[i].value = (uint16_t)i;
        nodes[i].next = head;
        head = (uint8_t)i;
    }
    uint8_t sorted = 0xFFu;
    while (head != 0xFFu) {
        const uint8_t n = head;
        head = nodes[n].next;
        uint8_t *link = &sorted;
        while (*link != 0xFFu && nodes[*link].key < nodes[n].key) link = &nodes[*link].next;
        nodes[n].next = *link;
        *link = n;
    }
    for (unsigned probe = 0; probe < 16u; ++probe) {
        const int16_t want = nodes[(probe * 7u) % NODES].key;
        unsigned steps = 0;
        uint8_t at = sorted;
        while (at != 0xFFu && nodes[at].key != want) {
            at = nodes[at].next;
            steps++;
        }
        crc = crc16(crc, steps, 1u);
    }
    uint8_t reversed = 0xFFu;
    while (sorted != 0xFFu) {
        const uint8_t n = sorted;
        sorted = nodes[n].next;
        nodes[n].next = reversed;
        reversed = n;
    }
    for (uint8_t at = reversed; at != 0xFFu; at = nodes[at].next) crc = crc16(crc, (uint16_t)nodes[at].key, 2u);
    return crc;
}

/* ---- matrices: C = A x B (16-bit in, 32-bit out), add, shift, bit counts */
static uint16_t matrix_work(uint32_t *rnd, uint16_t crc)
{
    int16_t a[MAT][MAT], b[MAT][MAT];
    int32_t c[MAT][MAT];
    for (unsigned i = 0; i < MAT; ++i)
        for (unsigned j = 0; j < MAT; ++j) {
            a[i][j] = (int16_t)(next_random(rnd) & 0xFFFu) - 0x800;
            b[i][j] = (int16_t)(next_random(rnd) & 0xFFFu) - 0x800;
        }
    for (unsigned i = 0; i < MAT; ++i)
        for (unsigned j = 0; j < MAT; ++j) {
            int32_t sum = 0;
            for (unsigned k = 0; k < MAT; ++k) sum += (int32_t)a[i][k] * b[k][j];
            c[i][j] = sum;
        }
    uint32_t bits = 0;
    for (unsigned i = 0; i < MAT; ++i)
        for (unsigned j = 0; j < MAT; ++j) {
            const uint32_t v = (uint32_t)(c[i][j] + a[j][i]) >> 3;
            for (uint32_t x = v; x != 0u; x &= x - 1u) bits++;
            if ((i + j) % 5u == 0u) crc = crc16(crc, v, 4u);
        }
    return crc16(crc, bits, 2u);
}

/* ---- state machine: classify tokens in text that looks like numbers */
typedef enum { S_START, S_INT, S_FRAC, S_EXP_SIGN, S_EXP, S_BAD } state_t;

static uint16_t state_work(uint32_t *rnd, uint16_t crc)
{
    static const char alphabet[] = "0123456789.e-+, x";
    char text[TEXT];
    for (unsigned i = 0; i < TEXT; ++i) text[i] = alphabet[next_random(rnd) % (sizeof(alphabet) - 1u)];
    unsigned counts[6] = {0}, transitions = 0;
    state_t s = S_START;
    for (unsigned i = 0; i < TEXT; ++i) {
        const char ch = text[i];
        state_t n = s;
        if (ch == ',' || ch == ' ') {
            counts[s]++;
            n = S_START;
        } else {
            const bool digit = ch >= '0' && ch <= '9';
            switch (s) {
            case S_START: n = digit ? S_INT : (ch == '-' || ch == '+') ? S_INT : ch == '.' ? S_FRAC : S_BAD; break;
            case S_INT: n = digit ? S_INT : ch == '.' ? S_FRAC : ch == 'e' ? S_EXP_SIGN : S_BAD; break;
            case S_FRAC: n = digit ? S_FRAC : ch == 'e' ? S_EXP_SIGN : S_BAD; break;
            case S_EXP_SIGN: n = digit || ch == '-' || ch == '+' ? S_EXP : S_BAD; break;
            case S_EXP: n = digit ? S_EXP : S_BAD; break;
            default: n = S_BAD; break;
            }
        }
        transitions += n != s;
        s = n;
    }
    for (unsigned i = 0; i < 6u; ++i) crc = crc16(crc, counts[i], 2u);
    return crc16(crc, transitions, 2u);
}

uint16_t spk_sparkmark_iteration(uint32_t seed)
{
    uint32_t rnd = seed != 0u ? seed : 1u;
    uint16_t crc = 0xFFFFu;
    crc = list_work(&rnd, crc);
    crc = matrix_work(&rnd, crc);
    crc = state_work(&rnd, crc);
    return crc;
}
