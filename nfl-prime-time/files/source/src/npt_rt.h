#pragma once
#include <cstdint>
// npt_rt.cpp: what the game draws (camera, objects, bones), for real ray tracing
void NptRtNode(uint32_t render_node);                                  // 84B11CB8 entry
void NptRtPalette(uint32_t palette, uint32_t model, uint32_t pose);    // 84B0E7F0 entry
void NptRtConstants(uint32_t first, uint32_t source, uint32_t count);  // 84BA45B8 entry
void NptRtFrame();                                                     // after each guest swap
void NptRtDevice(uint32_t device);
