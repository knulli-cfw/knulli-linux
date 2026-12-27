// Second workload, NOT used for PGO training: different vertex formats, textures, render targets,
// copies, kernel objects, file reads, FPU code.
#include <pspkernel.h>
#include <pspdisplay.h>
#include <pspgu.h>
#include <pspgum.h>
#include <string.h>
#include <stdio.h>
#include <math.h>
PSP_MODULE_INFO("a133bench2", 0, 1, 1);
PSP_MAIN_THREAD_ATTR(THREAD_ATTR_USER | THREAD_ATTR_VFPU);
PSP_HEAP_SIZE_KB(4096);
static unsigned int __attribute__((aligned(64))) list[131072];
typedef struct { float u, v; unsigned c; float nx, ny, nz, x, y, z; } FV;
typedef struct { short u, v; unsigned short c, p; float x, y, z; } MVx;
static FV __attribute__((aligned(16))) fv[1024];
static MVx __attribute__((aligned(16))) sv[2048];
static unsigned char __attribute__((aligned(64))) t4[24][128 * 128 / 2];
static unsigned short __attribute__((aligned(64))) t16[16][64 * 64];
static unsigned short __attribute__((aligned(64))) clut[24][16];
static unsigned char __attribute__((aligned(64))) blk[65536];
static unsigned rngs = 99; static unsigned rnd(void) { rngs = rngs * 1664525u + 1013904223u; return rngs >> 8; }
static SceUID ev, mp, th; static volatile int quit; static volatile unsigned got;
static int worker(SceSize a, void *p) { while (!quit) { u32 o; sceKernelWaitEventFlag(ev, 1, 0x21, &o, 0); int b[8]; int r; for (int i = 0; i < 20; i++) { sceKernelReceiveMsgPipe(mp, b, 32, 0, &r, 0); got = got * 31 + b[i & 7]; } sceKernelSetEventFlag(ev, 2); } return 0; }
static float physics(int f) {
	static float px[600], v[600]; float e = 0;
	for (int i = 0; i < 600; i++) { v[i] += sinf(px[i] * 0.1f + f) * 0.01f; px[i] += v[i]; if (px[i] > 50) { px[i] = 50; v[i] = -v[i] * 0.5f; } if (px[i] < -50) { px[i] = -50; v[i] = -v[i] * 0.5f; } e += sqrtf(px[i] * px[i] + 1) * v[i]; }
	return e;
}
int main(int argc, char **argv) {
	for (int i = 0; i < 1024; i++) { FV *v = &fv[i]; v->u = (rnd() & 255) / 64.f; v->v = (rnd() & 255) / 64.f; v->c = rnd() | 0xff000000; v->nx = 0; v->ny = 1; v->nz = 0; v->x = (int)(rnd() % 40) - 20; v->y = (int)(rnd() % 40) - 20; v->z = (int)(rnd() % 40) - 20; }
	for (int i = 0; i < 2048; i++) { MVx *v = &sv[i]; v->u = rnd(); v->v = rnd(); v->c = rnd(); v->x = (int)(rnd() % 40) - 20; v->y = (int)(rnd() % 40) - 20; v->z = (int)(rnd() % 40) - 20; }
	for (int t = 0; t < 24; t++) { for (int i = 0; i < 8192; i++) t4[t][i] = rnd(); for (int i = 0; i < 16; i++) clut[t][i] = rnd(); }
	for (int t = 0; t < 16; t++) for (int i = 0; i < 4096; i++) t16[t][i] = rnd();
	ev = sceKernelCreateEventFlag("e", 0, 0, 0); mp = sceKernelCreateMsgPipe("m", 2, 0, (void *)256, 0);
	th = sceKernelCreateThread("w", worker, 0x11, 0x4000, THREAD_ATTR_USER, 0); sceKernelStartThread(th, 0, 0);
	sceKernelDcacheWritebackAll();
	sceGuInit(); sceGuStart(GU_DIRECT, list); sceGuDrawBuffer(GU_PSM_8888, (void *)0, 512); sceGuDispBuffer(480, 272, (void *)0x88000, 512); sceGuDepthBuffer((void *)0x110000, 512);
	sceGuOffset(1808, 1912); sceGuViewport(2048, 2048, 480, 272); sceGuDepthRange(65535, 0); sceGuScissor(0, 0, 480, 272); sceGuEnable(GU_SCISSOR_TEST); sceGuDepthFunc(GU_GEQUAL); sceGuEnable(GU_DEPTH_TEST);
	sceGuEnable(GU_TEXTURE_2D); sceGuEnable(GU_CULL_FACE); sceGuFinish(); sceGuSync(0, 0); sceGuDisplay(1);
	unsigned sum = 0; float e = 0;
	for (int f = 0; f < FRAMES; f++) {
		e += physics(f); unsigned q; memcpy(&q, &e, 4); sum = sum * 31 + (q >> 6);
		sceKernelSetEventFlag(ev, 1); for (int i = 0; i < 20; i++) { int b[8] = {i, f, sum}; sceKernelSendMsgPipe(mp, b, 32, 0, 0, 0); } u32 o; sceKernelWaitEventFlag(ev, 2, 0x21, &o, 0);
		int fd = sceIoOpen(argv[0], PSP_O_RDONLY, 0); if (fd >= 0) { sceIoLseek(fd, (f * 4096) & 0xffff, 0); sceIoRead(fd, blk, 16384); sceIoClose(fd); }
		sceGuStart(GU_DIRECT, list); sceGuClearColor(0); sceGuClearDepth(0);
		for (int pass = 0; pass < 2; pass++) {
			if (!pass) { sceGuDrawBufferList(GU_PSM_5650, (void *)0x154000, 256); sceGuScissor(0, 0, 256, 128); } else { sceGuDrawBufferList(GU_PSM_8888, (void *)(f & 1 ? 0x88000 : 0), 512); sceGuScissor(0, 0, 480, 272); }
			sceGuClear(5); sceGumMatrixMode(GU_PROJECTION); sceGumLoadIdentity(); sceGumPerspective(60, 16 / 9.f, 1, 500);
			ScePspFVector3 eye = {0, 0, 80}, at = {f * 0.1f, 0, 0}, up = {0, 1, 0}; sceGumMatrixMode(GU_VIEW); sceGumLoadIdentity(); sceGumLookAt(&eye, &at, &up);
			sceGuEnable(GU_LIGHTING); sceGuEnable(GU_LIGHT0); sceGuEnable(GU_LIGHT1); ScePspFVector3 l = {10, 20, 30}; sceGuLight(0, GU_POINTLIGHT, GU_DIFFUSE_AND_SPECULAR, &l); sceGuLight(1, GU_DIRECTIONAL, GU_DIFFUSE, &l); sceGuLightAtt(0, 0, 0.1f, 0); sceGuSpecular(12);
			for (int d = 0; d < (pass ? 160 : 60); d++) {
				int t = d % 40; if (t < 24) { sceGuClutMode(GU_PSM_5650, 0, 15, 0); sceGuClutLoad(2, clut[t]); sceGuTexMode(GU_PSM_T4, 0, 0, 1); sceGuTexImage(0, 128, 128, 128, t4[t]); } else { sceGuTexMode(GU_PSM_5551, 0, 0, 0); sceGuTexImage(0, 64, 64, 64, t16[t - 24]); }
				sceGuTexFunc(d & 1 ? GU_TFX_MODULATE : GU_TFX_REPLACE, GU_TCC_RGBA); sceGuTexFilter(d & 2 ? GU_LINEAR : GU_NEAREST, GU_LINEAR); sceGuFrontFace(d & 4 ? GU_CW : GU_CCW);
				sceGumMatrixMode(GU_MODEL); sceGumLoadIdentity(); ScePspFVector3 p = {(int)(rnd() % 60) - 30, (int)(rnd() % 40) - 20, (int)(rnd() % 40) - 20}; sceGumTranslate(&p); sceGumRotateZ(d + f * 0.1f);
				if (d < 60) sceGumDrawArray(GU_TRIANGLES, GU_TEXTURE_32BITF | GU_COLOR_8888 | GU_NORMAL_32BITF | GU_VERTEX_32BITF | GU_TRANSFORM_3D, 90, 0, fv + (d * 8)); else { sceGuDisable(GU_LIGHTING); sceGumDrawArray(d & 1 ? GU_TRIANGLE_FAN : GU_TRIANGLE_STRIP, GU_TEXTURE_16BIT | GU_COLOR_5650 | GU_VERTEX_32BITF | GU_TRANSFORM_3D, 20, 0, sv + d * 10); }
			}
			sceGuDisable(GU_LIGHTING);
		}
		sceGuTexMode(GU_PSM_5650, 0, 0, 0); sceGuTexImage(0, 256, 128, 256, (void *)0x04154000); sceGuDisable(GU_DEPTH_TEST); sceGuDisable(GU_CULL_FACE); sceGuEnable(GU_BLEND); sceGuBlendFunc(GU_ADD, GU_FIX, GU_FIX, 0x808080, 0x808080);
		for (int i = 0; i < 200; i++) { struct { float u, v; unsigned c; float x, y, z; } *w = sceGuGetMemory(48); w[0].u = i % 200; w[0].v = i / 2; w[0].c = ~0u; w[0].x = (i % 20) * 24; w[0].y = (i / 20) * 27; w[0].z = 0; w[1] = w[0]; w[1].u += 24; w[1].v += 27; w[1].x += 24; w[1].y += 27; sceGuDrawArray(GU_SPRITES, GU_TEXTURE_32BITF | GU_COLOR_8888 | GU_VERTEX_32BITF | GU_TRANSFORM_2D, 2, 0, w); }
		sceGuDisable(GU_BLEND); sceGuEnable(GU_DEPTH_TEST); sceGuEnable(GU_CULL_FACE);
		sceGuCopyImage(GU_PSM_5551, 0, 0, 32, 32, 64, t16[0], 0, 0, 64, t16[1 + f % 15]);
		sceGuFinish(); sceGuSync(0, 0); sceDisplayWaitVblankStart(); sceGuSwapBuffers();
	}
	quit = 1; char buf[100]; int n = snprintf(buf, sizeof buf, "a133bench2 frames=%d cpu=%08x\n", FRAMES, sum ^ got);
	sceIoDevctl("kemulator:", 2, buf, n, 0, 0); sceKernelExitGame(); return 0;
}
