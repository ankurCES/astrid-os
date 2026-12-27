# Builds the CardputerZero's program on Debian (build.sh does that in a container), and with DEVICE=UCONSOLE the uConsole's. LIB is where M5GFX and RadioLib are, OUT where the pieces go.
LIB ?= ../build/zero/lib
OUT ?= ../build/zero/obj
F = -O2 -std=gnu++17 -DLGFX_LINUX_FB -DRADIOLIB_NON_ARDUINO -DMESH_HZ=$(or $(MESH_HZ),906875000) -I$(LIB)/M5GFX/src -I$(LIB)/RadioLib/src $(if $(DEVICE),-D$(DEVICE))
SRC = $(shell find $(LIB)/M5GFX/src/lgfx/v1 $(LIB)/M5GFX/src/lgfx/utility $(LIB)/M5GFX/src/lgfx/Fonts -maxdepth 3 \( -name '*.cpp' -o -name '*.c' \) | grep -v 'platforms/esp\|platforms/sdl\|platforms/opencv\|/panel/') $(shell find $(LIB)/RadioLib/src -name '*.cpp' | grep -v /hal/)
OBJ = $(patsubst $(LIB)/%,$(OUT)/%.o,$(SRC))
$(OUT)/astrid: $(wildcard src/* ../uconsole/src/*) ../cardputer/src/core.h assets/icon.vlw assets/icons.vlw $(OUT)/libs.a
	g++ $(F) -Wall -Wno-misleading-indentation -Wno-parentheses -Wno-unused-variable -Wno-sign-compare -o $@ src/main.cpp $(OUT)/libs.a -lcrypto -lpthread
$(OUT)/libs.a: $(OBJ)
	ar rcs $@ $^
$(OUT)/%.cpp.o: $(LIB)/%.cpp
	@mkdir -p $(@D); g++ $(F) -w -c $< -o $@
$(OUT)/%.c.o: $(LIB)/%.c
	@mkdir -p $(@D); gcc -O2 -w -I$(LIB)/M5GFX/src -c $< -o $@
