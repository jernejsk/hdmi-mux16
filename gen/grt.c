/* Two-layer grid A* for gen/grouter.py.
 *
 * A cell is free for net n when it is not hard-blocked and every stamp on it belongs to n:
 * stamps keep the count, the sum and the sum of squares of the net ids, and all ids equal n
 * exactly when sum == cnt * n and sum2 == cnt * n * n. The stamps of routed (not fixed) copper
 * are also kept apart, so a search may cross them at a cost (rip-up mode).
 */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
	int nx, ny;
	const uint8_t *hard;              /* [2][ny][nx] */
	const int16_t *cnt; const int32_t *s1; const int64_t *s2;     /* all stamps */
	const int16_t *rcnt; const int32_t *rs1; const int64_t *rs2;  /* routed stamps */
	const uint8_t *pen;               /* [2][ny][nx] extra cost per step, 1/16 units */
	const uint8_t *novia;             /* [ny][nx] */
} grid_t;

static int own(int c, int64_t a, int64_t b, int64_t n)
{
	return c == 0 || (a == c * n && b == c * n * n);
}

/* 0 blocked, 1 free, 2 free only by crossing routed copper */
static int cell(const grid_t *g, int i, int n, int soft)
{
	if (g->hard[i])
		return 0;
	if (own(g->cnt[i], g->s1[i], g->s2[i], n))
		return 1;
	if (!soft)
		return 0;
	if (own(g->cnt[i] - g->rcnt[i], g->s1[i] - g->rs1[i], g->s2[i] - g->rs2[i], n))
		return 2;
	return 0;
}

static int disk(const grid_t *g, int l, int x, int y, const int *off, int noff, int n, int soft)
{
	int worst = 1;

	for (int k = 0; k < noff; k++) {
		int xx = x + off[2 * k], yy = y + off[2 * k + 1];
		if (xx < 0 || yy < 0 || xx >= g->nx || yy >= g->ny)
			return 0;
		int c = cell(g, (l * g->ny + yy) * g->nx + xx, n, soft);
		if (!c)
			return 0;
		if (c == 2)
			worst = 2;
	}
	return worst;
}

typedef struct { float f; int32_t n; } hn_t;

static hn_t *heap;
static int hlen, hcap;

static void hpush(float f, int32_t n)
{
	if (hlen == hcap) {
		hcap = hcap ? hcap * 2 : 1 << 16;
		heap = realloc(heap, hcap * sizeof(*heap));
	}
	int i = hlen++;
	while (i) {
		int p = (i - 1) / 2;
		if (heap[p].f <= f)
			break;
		heap[i] = heap[p];
		i = p;
	}
	heap[i].f = f;
	heap[i].n = n;
}

static hn_t hpop(void)
{
	hn_t top = heap[0], last = heap[--hlen];
	int i = 0;
	for (;;) {
		int c = 2 * i + 1;
		if (c >= hlen)
			break;
		if (c + 1 < hlen && heap[c + 1].f < heap[c].f)
			c++;
		if (heap[c].f >= last.f)
			break;
		heap[i] = heap[c];
		i = c;
	}
	heap[i] = last;
	return top;
}

int grt_last_exp;

static float *gs;
static int32_t *par;
static int32_t *touched;
static uint8_t *closed;
static size_t ntouched, gsize;

static float hdist(int x, int y, const int *bb)
{
	int dx = x < bb[0] ? bb[0] - x : x > bb[2] ? x - bb[2] : 0;
	int dy = y < bb[1] ? bb[1] - y : y > bb[3] ? y - bb[3] : 0;
	int a = dx < dy ? dx : dy, b = dx < dy ? dy : dx;
	return (float)(b - a) + 1.41421356f * a;
}

/*
 * st: [2][ny][nx], bit 0 source, bit 1 target. bb: target bounding box (x0 y0 x1 y1, cells), then
 * the search window (x0 y0 x1 y1).
 * toff/voff: (dx, dy) offsets that must be free around a track centre / a via (both layers).
 * cost: via, layer 0, layer 1, crossing routed copper (per step), heuristic weight (> 1 trades
 * path length for speed). Returns the path length written
 * to out as (layer, x, y) triples from target back to source, 0 when there is none, -1 if out is
 * too small.
 */
int grt_route(int nx, int ny, const uint8_t *hard, const int16_t *cnt, const int32_t *s1,
	      const int64_t *s2, const int16_t *rcnt, const int32_t *rs1, const int64_t *rs2,
	      const uint8_t *pen, const uint8_t *novia, const uint8_t *st, const int *bb,
	      int net, int soft, const int *toff, int ntoff, const int *voff, int nvoff,
	      const float *cost, int maxexp, int *out, int maxout)
{
	grid_t g = { nx, ny, hard, cnt, s1, s2, rcnt, rs1, rs2, pen, novia };
	size_t N = (size_t)2 * nx * ny;
	static const int dx[8] = { 1, -1, 0, 0, 1, 1, -1, -1 }, dy[8] = { 0, 0, 1, -1, 1, -1, 1, -1 };
	float lc[2] = { cost[1], cost[2] };
	int found = -1, exp = 0;
	float hw = cost[4];

	if (gsize != N) {
		free(gs); free(par); free(touched); free(closed);
		closed = calloc(N, 1);
		gs = malloc(N * sizeof(*gs));
		par = malloc(N * sizeof(*par));
		touched = malloc(N * sizeof(*touched));
		for (size_t i = 0; i < N; i++)
			gs[i] = INFINITY;
		gsize = N;
	}
	ntouched = 0;
	hlen = 0;
	for (size_t i = 0; i < N; i++) {
		if (!(st[i] & 1))
			continue;
		int l = i / ((size_t)nx * ny), r = i % ((size_t)nx * ny), x = r % nx, y = r / nx;
		if (x < bb[4] || y < bb[5] || x > bb[6] || y > bb[7])
			continue;
		if (!disk(&g, l, x, y, toff, ntoff, net, 0))
			continue;
		gs[i] = 0;
		par[i] = -1;
		touched[ntouched++] = i;
		hpush(hw * hdist(x, y, bb), i);
	}
	while (hlen) {
		hn_t h = hpop();
		int32_t i = h.n;
		int l = i / (nx * ny), r = i % (nx * ny), x = r % nx, y = r / nx;
		float gi = gs[i];
		if (h.f > gi + hw * hdist(x, y, bb) + 1e-3f)
			continue;                            /* stale */
		if (closed[i])
			continue;
		closed[i] = 1;
		if (st[i] & 2) {
			found = i;
			break;
		}
		if (++exp > maxexp)
			break;
		for (int k = 0; k < 9; k++) {
			int nl = l, xx = x, yy = y, c;
			float step;
			if (k < 8) {
				xx = x + dx[k];
				yy = y + dy[k];
				if (xx < bb[4] || yy < bb[5] || xx > bb[6] || yy > bb[7])
					continue;
				if (closed[(l * ny + yy) * nx + xx])
					continue;
				c = disk(&g, l, xx, yy, toff, ntoff, net, soft);
				if (!c)
					continue;
				step = (k < 4 ? 1.0f : 1.41421356f) *
				       (lc[l] + pen[(l * ny + yy) * nx + xx] / 16.0f + (c == 2 ? cost[3] : 0));
			} else {
				if (novia[y * nx + x] || closed[((1 - l) * ny + y) * nx + x])
					continue;
				nl = 1 - l;
				int c0 = disk(&g, 0, x, y, voff, nvoff, net, soft);
				int c1 = c0 ? disk(&g, 1, x, y, voff, nvoff, net, soft) : 0;
				if (!c1)
					continue;
				step = cost[0] + ((c0 == 2 || c1 == 2) ? cost[3] * 8 : 0);
			}
			int32_t j = (nl * ny + yy) * nx + xx;
			float gj = gi + step;
			if (gj < gs[j]) {
				if (gs[j] == INFINITY)
					touched[ntouched++] = j;
				gs[j] = gj;
				par[j] = i;
				hpush(gj + hw * hdist(xx, yy, bb), j);
			}
		}
	}
	int len = 0;
	if (found >= 0) {
		for (int32_t i = found; i >= 0; i = par[i]) {
			if (len >= maxout) {
				len = -1;
				break;
			}
			int l = i / (nx * ny), r = i % (nx * ny);
			out[3 * len] = l;
			out[3 * len + 1] = r % nx;
			out[3 * len + 2] = r / nx;
			len++;
		}
	}
	for (size_t k = 0; k < ntouched; k++) {
		gs[touched[k]] = INFINITY;
		closed[touched[k]] = 0;
	}
	grt_last_exp = exp;
	return len;
}
