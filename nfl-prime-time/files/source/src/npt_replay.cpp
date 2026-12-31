// Instant replays at 60 pictures a second (Drew, 26 Dec 2026). The game asks for its picture rate with
// sub_8467B8F0(who, vblanks per picture, fixed step): who 0 = the replays after a play (846343A8 on, 84634460 off),
// 2 = the film scenes, 3 = the player's own replay (847138A8 on, 847132D8 / 847116F0 off). The highest request of all
// goes to the swap interval [0x84EEC3EC]; with a fixed step the frame time is interval / 60 (sub_846911C8), else it is
// measured. They ask for 2 (30 pictures a second, for the console's sake). Asked for 1 here instead, they play at the
// same speed with twice the pictures.
#include <cstdint>
#include <string>

#include <rex/cvar.h>
#include <rex/ppc.h>

REXCVAR_DEFINE_BOOL(npt_replay_60, true, "NPT", "Instant replays and film scenes at 60 pictures a second (the game: 30)");

void NptTestNote(const std::string& text);  // npt_test.cpp
int g_npt_film = 0;                          // which of them runs, one bit each (npt_rt.cpp counts new pictures in tests)

// 0x8467B8F0, first instruction.
void NptFrameInterval_8467B8F0(PPCRegister& r3, PPCRegister& r4, PPCRegister& r5) {
  if (r3.u32 > 6) return;
  NptTestNote("picture rate asked by " + std::to_string(r3.u32) + ": every " + std::to_string(r4.u32) + " vblanks, fixed step " + std::to_string(r5.u32));
  g_npt_film = r4.u32 == 2 ? g_npt_film | 1 << r3.u32 : g_npt_film & ~(1 << r3.u32);
  if (REXCVAR_GET(npt_replay_60) && r4.u32 == 2) r4.u64 = 1;
}
