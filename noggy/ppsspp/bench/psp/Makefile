TARGET = bench
OBJS = main.o
CFLAGS = -O2 -G0 -Wall -DFRAMES=$(FRAMES)
BUILD_PRX = 1
LIBS = -lpspgum_vfpu -lpspgu -lpspsascore -lpspvfpu -lm
PSPSDK=$(shell psp-config --pspsdk-path)
include $(PSPSDK)/lib/build.mak
