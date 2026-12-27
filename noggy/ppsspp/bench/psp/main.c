// Synthetic open-world-style load for PPSSPP: many small textured draws, state changes,
// CLUT textures, software-skinned characters, VFPU maths, semaphores and SAS voices.
#include <pspkernel.h>
#include <pspdisplay.h>
#include <pspgu.h>
#include <pspgum.h>
#include <pspsascore.h>
#include <string.h>
#include <stdio.h>
#include <math.h>
#ifndef FRAMES
#define FRAMES 60
#endif
PSP_MODULE_INFO("a133bench", 0, 1, 1);
PSP_MAIN_THREAD_ATTR(THREAD_ATTR_USER | THREAD_ATTR_VFPU);
PSP_HEAP_SIZE_KB(4096);
static unsigned int __attribute__((aligned(64))) list[2][131072];
typedef struct { unsigned char u, v; unsigned short c; short x, y, z; } BV;            // GTA-like packed vertex
typedef struct { unsigned char w[4]; unsigned char u, v; signed char nx, ny, nz; signed char pad; short x, y, z; } SV;
#define MESHES 48
#define MV 40
#define MI 96
static BV __attribute__((aligned(16))) mv[MESHES][MV];
static unsigned short __attribute__((aligned(16))) mi[MESHES][MI];
#define SKV 256
static SV __attribute__((aligned(16))) sv[SKV];
static unsigned short __attribute__((aligned(16))) si[SKV * 3];
#define TEX 40
static unsigned char __attribute__((aligned(64))) tex[TEX][64 * 64];
static unsigned int __attribute__((aligned(64))) clut[TEX][256];
static SceSasCore __attribute__((aligned(64))) sas;
static short __attribute__((aligned(64))) pcm[512 * 2];
static unsigned char __attribute__((aligned(64))) vag[16 * 256];
static unsigned rngs = 12345;
static unsigned rnd(void) { rngs = rngs * 1664525u + 1013904223u; return rngs >> 8; }
static SceUID semA, semB; static volatile int quit; static volatile unsigned audioSum;
static int audioThread(SceSize a, void *p) {
	while (!quit) {
		sceKernelWaitSema(semA, 1, 0);
		for (int i = 0; i < 3; i++) {
			__sceSasCore(&sas, pcm);
			audioSum = audioSum * 31 + (unsigned short)pcm[i * 40];
			if (__sceSasGetEndFlag(&sas)) for (int v = 0; v < 16; v++) __sceSasSetKeyOn(&sas, v);
		}
		sceKernelSignalSema(semB, 1);
	}
	return 0;
}
static float __attribute__((aligned(16))) xf[512][4];
static unsigned gameLogic(int f) {
	// integer/branchy part + VFPU part
	unsigned h = 0; static unsigned grid[4096];
	for (int i = 0; i < 24000; i++) {
		unsigned k = (h * 33 + i * f) & 4095;
		if (grid[k] & 1) h += grid[(k + 7) & 4095] ^ i; else h ^= (grid[k] >> 3) + k;
		grid[k] = h + f;
	}
	ScePspFMatrix4 __attribute__((aligned(16))) m;
	gumLoadIdentity(&m); ScePspFVector3 r = {0.01f * f, 0.02f * f, 0}; gumRotateXYZ(&m, &r);
	for (int i = 0; i < 512; i++) {
		float *v = xf[i]; v[0] = i; v[1] = i * 0.5f; v[2] = f; v[3] = 1;
		__asm__ volatile("lv.q C000, 0(%1)\nlv.q C010, 16(%1)\nlv.q C020, 32(%1)\nlv.q C030, 48(%1)\n"
			"lv.q C100, 0(%0)\nvtfm4.q C110, M000, C100\nvdot.t S120, C110, C110\nvrsq.s S120, S120\nvscl.t C110, C110, S120\nsv.q C110, 0(%0)\n"
			:: "r"(v), "r"(&m) : "memory");
	}
	unsigned q; memcpy(&q, &xf[300][1], 4);
	return h ^ (q >> 8);
}
int main(void) {
	for (int m = 0; m < MESHES; m++) {
		for (int i = 0; i < MV; i++) { BV *b = &mv[m][i]; b->u = rnd(); b->v = rnd(); b->c = rnd() | 0x8000; b->x = rnd() % 20000 - 10000; b->y = rnd() % 20000 - 10000; b->z = rnd() % 20000 - 10000; }
		for (int i = 0; i < MI; i++) mi[m][i] = rnd() % MV;
	}
	for (int i = 0; i < SKV; i++) { SV *b = &sv[i]; memset(b, 0, sizeof *b); b->w[0] = 64; b->w[1] = 32; b->w[2] = 32; b->u = rnd(); b->v = rnd(); b->nx = rnd(); b->ny = rnd(); b->nz = rnd(); b->x = rnd() % 8000; b->y = rnd() % 8000; b->z = rnd() % 8000; }
	for (int i = 0; i < SKV * 3; i++) si[i] = rnd() % SKV;
	for (int t = 0; t < TEX; t++) { for (int i = 0; i < 4096; i++) tex[t][i] = (i / 3 + (rnd() & 7)) * (t + 1); for (int i = 0; i < 256; i++) clut[t][i] = rnd() | 0xff000000; }
	for (int b = 0; b < 256; b++) { vag[b * 16] = 0x20 | (rnd() % 8); vag[b * 16 + 1] = b == 255 ? 1 : 0; for (int i = 2; i < 16; i++) vag[b * 16 + i] = rnd(); }
	__sceSasInit(&sas, PSP_SAS_GRAIN_SIZE, PSP_SAS_VOICES_MAX, PSP_SAS_OUTPUTMODE_STEREO, 44100);
	for (int v = 0; v < 16; v++) {
		__sceSasSetVoice(&sas, v, vag, sizeof vag, 1); __sceSasSetPitch(&sas, v, 0x800 + v * 0x111);
		__sceSasSetVolume(&sas, v, 0x800, 0x700, 0, 0); __sceSasSetSimpleADSR(&sas, v, 0x00ff, 0x1fc0); __sceSasSetKeyOn(&sas, v);
	}
	semA = sceKernelCreateSema("a", 0, 0, 1, 0); semB = sceKernelCreateSema("b", 0, 0, 1, 0);
	SceUID th = sceKernelCreateThread("audio", audioThread, 0x12, 0x4000, THREAD_ATTR_USER | THREAD_ATTR_VFPU, 0); sceKernelStartThread(th, 0, 0);
	sceKernelDcacheWritebackAll();
	sceGuInit(); sceGuStart(GU_DIRECT, list[0]);
	sceGuDrawBuffer(GU_PSM_5650, (void *)0, 512); sceGuDispBuffer(480, 272, (void *)0x44000, 512); sceGuDepthBuffer((void *)0x88000, 512);
	sceGuOffset(2048 - 240, 2048 - 136); sceGuViewport(2048, 2048, 480, 272); sceGuDepthRange(65535, 0); sceGuScissor(0, 0, 480, 272); sceGuEnable(GU_SCISSOR_TEST);
	sceGuDepthFunc(GU_GEQUAL); sceGuEnable(GU_DEPTH_TEST); sceGuFrontFace(GU_CW); sceGuEnable(GU_TEXTURE_2D); sceGuShadeModel(GU_SMOOTH);
	sceGuFinish(); sceGuSync(0, 0); sceGuDisplay(GU_TRUE);
	unsigned sum = 0;
	for (int f = 0; f < FRAMES; f++) {
		sceKernelSignalSema(semA, 1);
		sum = sum * 31 + gameLogic(f + 1);
		clut[f % TEX][f & 255] ^= 0x010101; tex[(f * 3) % TEX][f & 4095]++;
		sceKernelDcacheWritebackAll();
		sceGuStart(GU_DIRECT, list[f & 1]);
		sceGuClearColor(0xff806040); sceGuClearDepth(0); sceGuClear(GU_COLOR_BUFFER_BIT | GU_DEPTH_BUFFER_BIT);
		sceGumMatrixMode(GU_PROJECTION); sceGumLoadIdentity(); sceGumPerspective(70, 16 / 9.f, 0.5f, 1000);
		sceGumMatrixMode(GU_VIEW); sceGumLoadIdentity(); ScePspFVector3 cam = {0, 0, -60}; sceGumTranslate(&cam); sceGumRotateY(f * 0.01f);
		sceGuFog(20, 200, 0xff808080); sceGuEnable(GU_FOG);
		sceGuTexFilter(GU_LINEAR, GU_LINEAR); sceGuTexWrap(GU_REPEAT, GU_REPEAT); sceGuTexScale(4, 4);
		unsigned s = rngs; rngs = 777;
		for (int d = 0; d < 700; d++) {
			int t = (d / 5) % TEX, m = rnd() % MESHES;
			if (d % 5 == 0) {
				sceGuClutMode(GU_PSM_8888, 0, 0xff, 0); sceGuClutLoad(32, clut[t]); sceGuTexMode(GU_PSM_T8, 0, 0, 0);
				sceGuTexImage(0, 64, 64, 64, tex[t]); sceGuTexFunc(GU_TFX_MODULATE, (t & 1) ? GU_TCC_RGBA : GU_TCC_RGB);
			}
			if (d == 500) { sceGuEnable(GU_BLEND); sceGuBlendFunc(GU_ADD, GU_SRC_ALPHA, GU_ONE_MINUS_SRC_ALPHA, 0, 0); sceGuDepthMask(1); }
			if (d % 30 == 10) { sceGuEnable(GU_ALPHA_TEST); sceGuAlphaFunc(GU_GREATER, 0x40, 0xff); }
			if (d % 30 == 20) sceGuDisable(GU_ALPHA_TEST);
			sceGumMatrixMode(GU_MODEL); sceGumLoadIdentity();
			ScePspFVector3 p = {(int)(rnd() % 100) - 50, (int)(rnd() % 40) - 20, (int)(rnd() % 100) - 50}; sceGumTranslate(&p); sceGumRotateY(d * 0.1f);
			sceGumDrawArray(d & 1 ? GU_TRIANGLES : GU_TRIANGLE_STRIP, GU_TEXTURE_8BIT | GU_COLOR_5551 | GU_VERTEX_16BIT | GU_INDEX_16BIT | GU_TRANSFORM_3D, 24 + (rnd() % 12) * 6, mi[m], mv[m]);
		}
		sceGuDepthMask(0); sceGuDisable(GU_BLEND); sceGuDisable(GU_ALPHA_TEST);
		ScePspFVector3 ld = {0, 0, 1}; sceGuLight(0, GU_DIRECTIONAL, GU_DIFFUSE, &ld); sceGuLightColor(0, GU_DIFFUSE, 0xffffff); sceGuAmbient(0x404040); sceGuEnable(GU_LIGHTING); sceGuEnable(GU_LIGHT0);
		for (int c = 0; c < 12; c++) {
			for (int b = 0; b < 4; b++) { ScePspFMatrix4 bm; gumLoadIdentity(&bm); ScePspFVector3 r = {0.1f * b, 0.05f * f, 0.2f * c}; gumRotateXYZ(&bm, &r); sceGuBoneMatrix(b, &bm); }
			sceGumMatrixMode(GU_MODEL); sceGumLoadIdentity(); ScePspFVector3 p = {c * 4 - 24, 0, 0}; sceGumTranslate(&p);
			for (int part = 0; part < 4; part++)
				sceGumDrawArray(GU_TRIANGLES, GU_WEIGHTS(4) | GU_WEIGHT_8BIT | GU_TEXTURE_8BIT | GU_NORMAL_8BIT | GU_VERTEX_16BIT | GU_INDEX_16BIT | GU_TRANSFORM_3D, 180, si + part * 180, sv);
		}
		sceGuDisable(GU_LIGHTING); rngs = s;
		// HUD
		sceGuDisable(GU_DEPTH_TEST); sceGuDisable(GU_FOG);
		for (int i = 0; i < 40; i++) {
			struct { unsigned short u, v; unsigned c; short x, y, z; } *q = sceGuGetMemory(2 * 16);
			q[0].u = 0; q[0].v = 0; q[0].c = 0xffffffff; q[0].x = i * 12; q[0].y = 4; q[0].z = 0; q[1] = q[0]; q[1].u = 12; q[1].v = 12; q[1].x += 12; q[1].y = 16;
			sceGuDrawArray(GU_SPRITES, GU_TEXTURE_16BIT | GU_COLOR_8888 | GU_VERTEX_16BIT | GU_TRANSFORM_2D, 2, 0, q);
		}
		sceGuEnable(GU_DEPTH_TEST);
		sceGuFinish(); sceGuSync(0, 0);
		sceKernelWaitSema(semB, 1, 0);
		sceDisplayWaitVblankStart(); sceGuSwapBuffers();
	}
	quit = 1;
	char buf[100]; int n = snprintf(buf, sizeof buf, "a133bench frames=%d cpu=%08x audio=%08x\n", FRAMES, sum, audioSum);
	sceIoDevctl("kemulator:", 2, buf, n, 0, 0); sceKernelExitGame(); return 0;
}
