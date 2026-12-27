# makes a do-nothing GLES/EGL/SDL library so only the emulator's own CPU work is measured
import re,glob
inc='/usr/include/'
txt=''.join(open(inc+f).read() for f in ('GLES3/gl32.h','GLES2/gl2ext.h'))
names=sorted(set(re.findall(r'GL_APICALL\s+[^;(]*?GL_APIENTRY\s+(gl\w+)\s*\(',txt)))
special='''glGetString glGetStringi glGetIntegerv glGetFloatv glGetShaderiv glGetProgramiv glCheckFramebufferStatus glCreateShader glCreateProgram glMapBufferRange glMapBufferOES glUnmapBuffer glGetUniformLocation glGetAttribLocation glFenceSync glClientWaitSync glUnmapBufferOES glGetShaderInfoLog glGetProgramInfoLog'''.split()
gens=[n for n in names if re.match(r'glGen(?!erate)',n)]
o=['''#define _GNU_SOURCE
#include <dlfcn.h>
#include <string.h>
#include <stdlib.h>
static unsigned id=1; static const char ext[]="GL_OES_rgb8_rgba8 GL_OES_depth24 GL_OES_depth_texture GL_OES_packed_depth_stencil GL_OES_vertex_array_object GL_OES_mapbuffer GL_OES_element_index_uint GL_EXT_blend_minmax GL_EXT_discard_framebuffer GL_EXT_texture_format_BGRA8888 GL_EXT_copy_image GL_OES_EGL_image GL_EXT_color_buffer_half_float GL_OES_standard_derivatives GL_EXT_draw_elements_base_vertex GL_EXT_texture_filter_anisotropic";
#define T thread_local
static _Thread_local char *buf;
const char *glGetString(unsigned n){switch(n){case 0x1F00:return "Imagination Technologies";case 0x1F01:return "PowerVR Rogue GE8300";case 0x1F02:return "OpenGL ES 3.2 build 1.11@5516664";case 0x8B8C:return "OpenGL ES GLSL ES 3.20 build 1.11@5516664";case 0x1F03:return ext;}return "";}
const char *glGetStringi(unsigned n,unsigned i){return "GL_OES_depth24";}
void glGetIntegerv(unsigned n,int*p){switch(n){case 0x821B:*p=3;break;case 0x821C:*p=2;break;case 0x821D:*p=16;break;case 0x0D33:*p=8192;break;default:*p=16;}}
void glGetFloatv(unsigned n,float*p){*p=16;}
void glGetShaderiv(unsigned s,unsigned n,int*p){*p=n==0x8B84?0:1;}
void glGetProgramiv(unsigned s,unsigned n,int*p){*p=n==0x8B84?0:1;}
void glGetShaderInfoLog(unsigned s,int n,int*l,char*b){if(l)*l=0;if(n&&b)*b=0;}
void glGetProgramInfoLog(unsigned s,int n,int*l,char*b){if(l)*l=0;if(n&&b)*b=0;}
unsigned glCheckFramebufferStatus(unsigned t){return 0x8CD5;}
unsigned glCreateShader(unsigned t){return id++;}
unsigned glCreateProgram(void){return id++;}
void *glMapBufferRange(unsigned t,long o,long l,unsigned a){if(!buf)buf=malloc(64<<20);return buf;}
void *glMapBufferOES(unsigned t,unsigned a){return glMapBufferRange(t,0,0,0);}
unsigned char glUnmapBuffer(unsigned t){return 1;}
unsigned char glUnmapBufferOES(unsigned t){return 1;}
int glGetUniformLocation(unsigned p,const char*n){return id++;}
int glGetAttribLocation(unsigned p,const char*n){return -1;}
void *glFenceSync(unsigned c,unsigned f){return (void*)8;}
unsigned glClientWaitSync(void*s,unsigned f,unsigned long t){return 0x911A;}
void *eglGetProcAddress(const char*n){return dlsym(RTLD_DEFAULT,n);}
void *SDL_GL_GetProcAddress(const char*n){return dlsym(RTLD_DEFAULT,n);}
int SDL_Init(unsigned f){return 0;} void SDL_Quit(void){} void *SDL_CreateWindow(const char*a,int b,int c,int d,int e,unsigned f){return (void*)8;} void SDL_DestroyWindow(void*w){}
void *SDL_GL_CreateContext(void*w){return (void*)8;} void SDL_GL_DeleteContext(void*c){} int SDL_GL_SetAttribute(int a,int b){return 0;} int SDL_GL_SetSwapInterval(int i){return 0;} void SDL_GL_SwapWindow(void*w){}
''']
for n in names:
    if n in special: continue
    if n in gens: o.append('void %s(int n,unsigned*p){while(n--)*p++=id++;}'%n)
    else: o.append('long %s(){return 0;}'%n)
for n in ('eglGetDisplay','eglInitialize','eglGetError','eglQueryString','eglGetCurrentDisplay','eglGetCurrentContext'): o.append('long %s(){return 0;}'%n)
open('/w/bench/stub.c','w').write('\n'.join(o))
