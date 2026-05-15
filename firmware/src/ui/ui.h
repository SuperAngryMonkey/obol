#pragma once
#include "config.h"
#include "state.h"

void ui_init();
void ui_show_screen(Screen which);
void ui_render();
Screen ui_current_screen();
void ui_mark_dirty();
