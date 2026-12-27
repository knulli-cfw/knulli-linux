// qemu TCG plugin: instruction counts and a simple cache model, split into
// emulator binary / near code (PPSSPP's generated code) / shared libraries, per symbol.
#include <qemu-plugin.h>
#include <glib.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
#define MAXCPU 64
enum { EXE, NEAR, LIB, NC };
static const char *cn[] = {"exe", "jit", "libs"};
typedef struct { uint64_t tag[16]; uint32_t t[16]; } Set;
typedef struct { Set *s; int sets, ways; uint32_t clk; } Cache;
static Cache L1I[MAXCPU], L1D[MAXCPU], L2; static GMutex l2m, tm;
static uint64_t insn[MAXCPU][NC], im[MAXCPU][NC], dm[MAXCPU][NC], l2miss[MAXCPU][NC], mem[MAXCPU][NC];
static int sim = 1, top = 40;
typedef struct { const char *name; uint64_t n[1]; } Sym;
static GHashTable *syms;
typedef struct { uint64_t pc; uint32_t bytes; int cls; Sym *sym; uint32_t n; } TB;
static void cinit(Cache *c, int size, int ways) { c->ways = ways; c->sets = size / 64 / ways; c->s = calloc(c->sets, sizeof(Set)); }
static int acc(Cache *c, uint64_t line) {
	Set *s = &c->s[line & (c->sets - 1)]; int v = 0; c->clk++;
	for (int i = 0; i < c->ways; i++) { if (s->tag[i] == line + 1) { s->t[i] = c->clk; return 1; } if (s->t[i] < s->t[v]) v = i; }
	s->tag[v] = line + 1; s->t[v] = c->clk; return 0;
}
static int cls(uint64_t a, uint64_t host) {
	uint64_t b = qemu_plugin_start_code(), e = qemu_plugin_end_code();
	if (a >= b && a < e) return EXE;
	static uint64_t pg[4096]; static int pc[4096]; int h = (host >> 12) & 4095, r = NEAR; if (pg[h] == host >> 12) return pc[h];
	FILE *f = fopen("/proc/self/maps", "r"); char l[512]; while (fgets(l, sizeof l, f)) { unsigned long x, y; if (sscanf(l, "%lx-%lx", &x, &y) == 2 && host >= x && host < y) { r = strchr(l, '/') ? LIB : NEAR; break; } } fclose(f);
	pc[h] = r; pg[h] = host >> 12; return r;
}
static void miss2(unsigned c, int k, uint64_t line) { g_mutex_lock(&l2m); int h = acc(&L2, line); g_mutex_unlock(&l2m); if (!h) l2miss[c][k]++; }
static void ex(unsigned c, void *u) {
	TB *t = u; c %= MAXCPU; insn[c][t->cls] += t->n; __atomic_fetch_add(&t->sym->n[0], t->n, __ATOMIC_RELAXED);
	if (sim) for (uint64_t l = t->pc >> 6; l <= (t->pc + t->bytes - 1) >> 6; l++) if (!acc(&L1I[c], l)) { im[c][t->cls]++; miss2(c, t->cls, l); }
}
static void memcb(unsigned c, qemu_plugin_meminfo_t i, uint64_t va, void *u) {
	int k = (int)(intptr_t)u; c %= MAXCPU; mem[c][k]++; if (!acc(&L1D[c], va >> 6)) { dm[c][k]++; miss2(c, k, va >> 6); }
}
static void trans(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
	size_t n = qemu_plugin_tb_n_insns(tb); TB *t = g_new0(TB, 1); t->pc = qemu_plugin_tb_vaddr(tb); t->n = n; t->bytes = n * 4; t->cls = cls(t->pc, (uint64_t)qemu_plugin_insn_haddr(qemu_plugin_tb_get_insn(tb, 0)));
	const char *s = t->cls == NEAR ? "[generated code]" : qemu_plugin_insn_symbol(qemu_plugin_tb_get_insn(tb, 0));
	if (!s) s = t->cls == LIB ? "[library]" : "[unknown]";
	g_mutex_lock(&tm); Sym *y = g_hash_table_lookup(syms, s); if (!y) { y = g_new0(Sym, 1); y->name = g_strdup(s); g_hash_table_insert(syms, (void *)y->name, y); } g_mutex_unlock(&tm);
	t->sym = y; qemu_plugin_register_vcpu_tb_exec_cb(tb, ex, QEMU_PLUGIN_CB_NO_REGS, t);
	if (sim) for (size_t i = 0; i < n; i++) qemu_plugin_register_vcpu_mem_cb(qemu_plugin_tb_get_insn(tb, i), memcb, QEMU_PLUGIN_CB_NO_REGS, QEMU_PLUGIN_MEM_RW, (void *)(intptr_t)t->cls);
}
static int cmp(const void *a, const void *b) { uint64_t x = (*(Sym **)a)->n[0], y = (*(Sym **)b)->n[0]; return x < y ? 1 : x > y ? -1 : 0; }
static void fin(qemu_plugin_id_t id, void *p) {
	GString *o = g_string_new("");
	for (int k = 0; k < NC; k++) { uint64_t a[5] = {0}; for (int c = 0; c < MAXCPU; c++) { a[0] += insn[c][k]; a[1] += mem[c][k]; a[2] += im[c][k]; a[3] += dm[c][k]; a[4] += l2miss[c][k]; }
		g_string_append_printf(o, "COUNT %-4s insn %12lu mem %12lu l1i_miss %10lu l1d_miss %10lu l2_miss %10lu\n", cn[k], a[0], a[1], a[2], a[3], a[4]); }
	for (int c = 0; c < MAXCPU; c++) if (insn[c][0] + insn[c][1] + insn[c][2] > 1000000) g_string_append_printf(o, "THREAD %d exe %lu jit %lu libs %lu\n", c, insn[c][0], insn[c][1], insn[c][2]);
	int n = g_hash_table_size(syms), i = 0; Sym **v = g_new(Sym *, n); GHashTableIter it; gpointer kk, vv; g_hash_table_iter_init(&it, syms); while (g_hash_table_iter_next(&it, &kk, &vv)) v[i++] = vv;
	qsort(v, n, sizeof *v, cmp); for (i = 0; i < n && i < top; i++) g_string_append_printf(o, "SYM %12lu %s\n", v[i]->n[0], v[i]->name);
	char *f = getenv("COUNT_OUT"); FILE *q = f ? fopen(f, "w") : stderr; fputs(o->str, q); if (f) fclose(q);
}
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv) {
	for (int i = 0; i < argc; i++) { if (!strncmp(argv[i], "sim=", 4)) sim = atoi(argv[i] + 4); if (!strncmp(argv[i], "top=", 4)) top = atoi(argv[i] + 4); }
	syms = g_hash_table_new(g_str_hash, g_str_equal); cinit(&L2, 512 << 10, 16); for (int c = 0; c < MAXCPU; c++) { cinit(&L1I[c], 32 << 10, 2); cinit(&L1D[c], 32 << 10, 4); }
	qemu_plugin_register_vcpu_tb_trans_cb(id, trans); qemu_plugin_register_atexit_cb(id, fin, NULL); return 0;
}
