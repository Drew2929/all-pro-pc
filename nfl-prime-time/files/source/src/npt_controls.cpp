// The buttons (Drew, 26 Dec 2026: "play the same but have the turbo on r2, juke left right on the analog stick, truck stick
// up, step back down ... like how madden is"; "it also has a charge meter just add it with the turbo").
// The game's own control table (sub_847B4870): 84D5CFF0 + (scheme * 25 + situation) * 148, one action code for each of 37
// inputs; the inputs in the order they are looked at: 84D5CEE0, 34 x (kind: 0 pressed, 1 held, 2 any, 3 stick .., input);
// an input's button bits: 820B43E0 + input * 4.
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
#include <rex/cvar.h>
#include <rex/memory/utils.h>
#include <rex/ppc.h>
#include <rex/system/kernel_state.h>
#include "guest_probe.h"
REXCVAR_DECLARE(std::string, npt_test_dir);
static uint8_t* At(uint32_t a) { return rex::system::kernel_state()->memory()->TranslateVirtual<uint8_t*>(a); }
constexpr uint32_t kRows = 0x84D5CFF0, kOrder = 0x84D5CEE0, kBits = 0x820B43E0;
REXCVAR_DEFINE_BOOL(npt_madden_controls, true, "NPT", "With the ball: RT is turbo and charge (hold it), right stick up trucks; left / right juke and down steps back as before (false: the game's own)");
void NptTestNote(const std::string& text);  // npt_test.cpp
static uint32_t Word(uint32_t a) { return rex::memory::load_and_swap<uint32_t>(At(a)); }
static void Put(uint32_t a, uint32_t v) { rex::memory::store_and_swap<uint32_t>(At(a), v); }
// Inputs: 0 A 1 B 2 X 3 Y 4 LT 5 RT 6 LB 7 RB 8 / 9 stick clicks, 17-20 right stick up down left right. Situations 10 and 12: he runs with the ball.
// Codes: 22 sprint (tapped) and charge (held), 35 truck (shoulder charge), 36 stutter, 37 / 39 juke, 38 step back.
constexpr int kInputs = 37, kRT = 5, kStickUp = 17;
constexpr uint32_t kRTBit = 0x20000;
static bool Runs(uint32_t situation) { return situation == 10 || situation == 12; }
static void Layout(bool ours) {
  static int32_t stock[3][2][2]; static bool have = false; static int now = -1;
  if (now == int(ours)) return;
  const uint32_t first = kRows + (0 * 25 + 10) * kInputs * 4;
  if (!have) { if (Word(first) != 22 || Word(first + kStickUp * 4) != 36) return; }  // not loaded yet, or not the table we know
  for (int scheme = 0; scheme < 3; ++scheme) for (int k = 0; k < 2; ++k) {
    const uint32_t row = kRows + (scheme * 25 + (k ? 12 : 10)) * kInputs * 4;
    if (!have) stock[scheme][k][0] = Word(row + kRT * 4), stock[scheme][k][1] = Word(row + kStickUp * 4);
    Put(row + kRT * 4, ours ? 22 : stock[scheme][k][0]);
    Put(row + kStickUp * 4, ours ? 35 : stock[scheme][k][1]);
  }
  have = true; now = ours;
}
// 0x847B5138 in 847B4870, once a frame for each pad: r31 = its inputs (+0 pressed now, +8 held, +12 situation), r25 = his
// player's control. The game sprints by tapping: while RT is held a new press comes every 0.17 s; held stays, so he charges too.
void NptControls_847B5138(PPCRegister& r31, PPCRegister& r25) {
  if (!std::string(REXCVAR_GET(npt_test_dir)).empty()) {
    static uint32_t sit = 99; static int told = 0;
    const uint32_t now = Word(r31.u32 + 12);
    if (now != sit && told < 300) { sit = now; ++told; char b[96]; std::snprintf(b, sizeof b, "situation %u at %08X, held %X", now, r31.u32, Word(r31.u32 + 8)); NptTestNote(b); }
  }
  if (!REXCVAR_GET(npt_madden_controls) || !Runs(Word(r31.u32 + 12))) return;
  static uint64_t last[8] = {};
  const uint32_t pad = ((r31.u32 - 0x84D5CFF0u - 11100u) / 10672u) & 7;
  const uint32_t held = Word(r31.u32 + 8), pressed = Word(r31.u32);
  const uint64_t now = GetTickCount64();
  if (pressed & kRTBit) last[pad] = now;
  else if ((held & kRTBit) && now - last[pad] >= 170) { last[pad] = now; Put(r31.u32, pressed | kRTBit); }
  if (!std::string(REXCVAR_GET(npt_test_dir)).empty()) {
    static uint32_t was = 0; static int told = 0;
    const uint32_t code = Word(r25.u32 + 28);
    if (code != was && told < 400) { was = code; ++told; char b[96]; std::snprintf(b, sizeof b, "carrier action %u, held %X pressed %X", code, held, Word(r31.u32)); NptTestNote(b); }
  }
}
// 0x847B5598, the code that was picked (r9): tests only
void NptControls_847B5598(PPCRegister& r9, PPCRegister& r31) {
  if (std::string(REXCVAR_GET(npt_test_dir)).empty() || !Runs(Word(r31.u32 + 12))) return;
  static int told = 0;
  if (told++ < 200) { char b[96]; std::snprintf(b, sizeof b, "with the ball: move %u, held %X, at %llu ms", r9.u32, Word(r31.u32 + 8), static_cast<unsigned long long>(GetTickCount64() % 1000000)); NptTestNote(b); }
}
bool NptTurboHeld(uint32_t held) { return REXCVAR_GET(npt_madden_controls) && (held & kRTBit); }  // sprint_stride.cpp
void NptControlsFrame() {
  static int n = 0;
  Layout(REXCVAR_GET(npt_madden_controls));
  const std::string dir = REXCVAR_GET(npt_test_dir);
  if (++n == 600 && !dir.empty() && GuestReadable(kOrder, 0x120) && GuestReadable(kBits, 148) && GuestReadable(kRows, 11100)) {
    std::ofstream out(dir + "/controls.bin", std::ios::binary);
    out.write(reinterpret_cast<const char*>(At(kOrder)), 0x110);
    out.write(reinterpret_cast<const char*>(At(kBits)), 148);
    out.write(reinterpret_cast<const char*>(At(kRows)), 11100);
  }
}
