// The players' size kind (card +0x10 bits 4-5). The game knows three (0, 1, 2) and most readers cap it at 2
// (848EA3B0, 848EA328, 847D1130). Two don't: 8491DE38 (the receiver breaking on his route) takes entry 3 of tables of
// three and reads a null animation there = the crash of 26 Dec 2026 15:28, and 84910E50 writes row 3 of a table of
// three. The stock roster has nobody with 3, the 2026 roster 120 players. Capped here for every roster and season.
#include <algorithm>
#include <cctype>
#include <cstdio>
#include <fstream>
#include <map>
#include <string>
#include <vector>
#include <rex/filesystem.h>
#include <rex/cvar.h>
#include <rex/ppc.h>
REXCVAR_DEFINE_INT32(npt_size_test, 0, "NPT", "Tests only: 1 = every receiver breaks as size kind 3 without the cap (the old crash), 2 = the same with the cap");
static void Cap(PPCRegister& r) { if (r.u32 > 2) r.u64 = 2; }
void NptSize_8491E020(PPCRegister& r9) {
  static const int test = REXCVAR_GET(npt_size_test);
  if (test) r9.u64 = 3;
  if (test != 1) Cap(r9);
}
void NptSize_84910E78(PPCRegister& r28) { Cap(r28); }
void NptSize_84744A48(PPCRegister& r3) { Cap(r3); }

// Players without a face (Drew, 26 Dec 2026: a head like a balloon on Jared Verse). 19 men added to the 2026 roster have all
// 130 face sliders at 0 (127 is the middle) and no legend head. Each gets the sliders of another man of his skin tone, always
// the same one. Done in the loaded roster every few seconds, so a franchise that was started before is covered as well.
#include <cstring>
#include <rex/memory/utils.h>
#include <rex/system/kernel_state.h>
#include "guest_probe.h"
static uint8_t* At(uint32_t a) { return rex::system::kernel_state()->memory()->TranslateVirtual<uint8_t*>(a); }
static uint32_t Word(uint32_t a) { return rex::memory::load_and_swap<uint32_t>(At(a)); }
int NptFaces(uint32_t base, uint32_t count) {
  constexpr uint32_t kSize = 0x14C, kFace = 0x37, kBytes = 0x83;
  auto skin = [](uint32_t p) { return (Word(p + 0x0C) >> 22) & 7; };
  auto legend = [](uint32_t p) { const uint32_t h = At(p + 10)[0] << 8 | At(p + 10)[1]; return h >= 0x1D00 && h <= 0x1EFF; };
  auto none = [](uint32_t p) { const uint8_t* b = At(p + kFace); for (uint32_t n = 1; n < kBytes; ++n) if (b[n]) return false; return true; };
  int done = 0;
  for (uint32_t i = 0; i < count; ++i) {
    const uint32_t p = base + i * kSize;
    if (At(p + 0x34)[0] >= 17 || !Word(p) || legend(p) || !none(p)) continue;
    for (uint32_t k = 1; k < count; ++k) {
      const uint32_t q = base + (i * 7 + k * 131) % count * kSize;
      if (At(q + 0x34)[0] >= 17 || legend(q) || none(q) || skin(q) != skin(p)) continue;
      std::memcpy(At(p + kFace), At(q + kFace), kBytes);
      ++done;
      break;
    }
  }
  return done;
}
void NptTestNote(const std::string& text);  // npt_test.cpp

// Real faces (Drew, 26 Dec 2026: "i want to bring over the real faces ... i have my own faces": his headshots). tools/faces/real
// makes a head shape and a face picture for each photo into textures\packs\Real Faces; names.txt there says "<number> <First
// Last>". The game's own way for one face per player (nfl2k5_faces.cpp, nfl2k5_heads.cpp) shows them, found by name.
REXCVAR_DEFINE_INT32(npt_face_all, -1, "NPT", "Tests only: every player wears this real face number");
REXCVAR_DEFINE_BOOL(npt_real_faces, true, "NPT", "Players with a photo in textures/packs/Real Faces have their real face");
static std::string NameOnly(const std::string& s) {  // letters only, no Jr. / III
  std::string word, out;
  std::vector<std::string> words;
  for (char c : s + " ") { if (c == ' ') { if (!word.empty()) words.push_back(word); word.clear(); } else if (std::isalpha(static_cast<unsigned char>(c))) word += char(std::tolower(static_cast<unsigned char>(c))); }
  while (words.size() > 2 && (words.back() == "jr" || words.back() == "sr" || words.back() == "ii" || words.back() == "iii" || words.back() == "iv" || words.back() == "v")) words.pop_back();
  for (const auto& w : words) out += w;
  return out;
}
static std::string Letters(uint32_t text) {
  std::string s;
  if (text < 0x10000 || !GuestReadable(text, 2)) return s;
  for (int i = 0; i < 40 && GuestReadable(text + i * 2, 2); ++i) { const uint32_t c = At(text + i * 2)[0] << 8 | At(text + i * 2)[1]; if (!c) break; s += c < 128 ? char(c) : '?'; }
  return s;
}
struct RealFace { int id, tone, position; };  // tone: the skin tone of the photo; position -1 = any (two men can share a name)
static const RealFace* FindFace(uint32_t player) {
  static const std::multimap<std::string, RealFace> names = [] {
    std::multimap<std::string, RealFace> m;
    std::ifstream in(rex::filesystem::GetExecutableFolder() / "textures" / "packs" / "Real Faces" / "names.txt");
    RealFace f; std::string name;
    while (in >> f.id >> f.tone >> f.position && std::getline(in, name)) m.emplace(NameOnly(name), f);
    return m;
  }();
  if (names.empty()) return nullptr;
  const auto range = names.equal_range(NameOnly(Letters(Word(player + 4)) + " " + Letters(Word(player))));
  for (auto it = range.first; it != range.second; ++it) if (it->second.position < 0 || it->second.position == At(player + 0x34)[0]) return &it->second;
  return nullptr;
}
int NptRealFace(uint32_t player) {
  if (!REXCVAR_GET(npt_real_faces)) return -1;
  if (const int all = REXCVAR_GET(npt_face_all); all >= 0) return all;
  const RealFace* f = FindFace(player);
  return f ? f->id : -1;
}
// 0x84B39A1C in 84B39758, right after the game asked for a sound channel (84BF4038 -> [r1 + 80], r3 = its answer). Without one it
// went on and crashed. Now the sound waits: its state stays "wanted", and the next pass asks again.
bool NptVoice_84B39A1C(PPCRegister& r1, PPCRegister& r3) {
  if (r3.s32 >= 0 && Word(r1.u32 + 80)) return false;
  static int told = 0;
  if (told++ < 20) { char b[80]; std::snprintf(b, sizeof b, "no sound channel (%08X), asked again later", r3.u32); NptTestNote(b); }
  return true;
}
void NptFacesFrame() {
  static int n = 0;
  if (n % 300 == 0) {  // tests: how much of the console's own memory for sound and pictures is left
    auto* m = rex::system::kernel_state()->memory();
    static uint32_t least = ~0u;
    std::string o = "free console memory:";
    for (uint32_t size : {4096u, 65536u, 16u << 20}) if (auto* h = m->LookupHeapByType(true, size)) { const uint32_t kb = uint32_t(uint64_t(h->unreserved_page_count()) * h->page_size() / 1024); o += " " + std::to_string(size >> 10) + "K pages " + std::to_string(kb) + " KB"; if (size == 4096) least = std::min(least, kb); }
    NptTestNote(o + ", least " + std::to_string(least));
  }
  if (++n % 90) return;
  if (!GuestReadable(0x8505D794u, 4)) return;
  const uint32_t db = Word(0x8505D794u);
  if (db < 0x10000 || !GuestReadable(db, 0x28)) return;
  const uint32_t count = Word(db), base = Word(db + 4);
  if (count < 100 || count > 4096 || base < 0x10000 || !GuestReadable(base, count * 0x14C)) return;
  if (const int done = NptFaces(base, count)) NptTestNote("faces given to " + std::to_string(done) + " players without one");
  // A real face goes on the game's plain head. Look-alikes picked for the roster wear old players' scanned heads (+0x0A).
  static uint32_t seen = 0;
  if (seen == base + count && n % 1800) return;
  seen = base + count;
  if (!REXCVAR_GET(npt_real_faces)) return;
  int plain = 0, tones = 0, real = 0;
  for (uint32_t i = 0; i < count; ++i) {
    const uint32_t p = base + i * 0x14C, h = At(p + 10)[0] << 8 | At(p + 10)[1];
    if (At(p + 0x34)[0] >= 17 || !Word(p)) continue;
    const RealFace* f = FindFace(p);
    if (!f) continue;
    ++real;
    const uint32_t w = Word(p + 0x0C);  // the arms and legs go with the photo
    if (f->tone >= 0 && f->tone <= 5 && ((w >> 22) & 7) != uint32_t(f->tone)) { rex::memory::store_and_swap<uint32_t>(At(p + 0x0C), (w & ~(7u << 22)) | uint32_t(f->tone) << 22); ++tones; }
    if (h < 0x1D00 || h > 0x1EFF) continue;
    At(p + 10)[0] = At(p + 10)[1] = 0;
    ++plain;
  }
  if (plain || tones) { NptTestNote("real faces: " + std::to_string(real) + " players, plain heads " + std::to_string(plain) + ", skin tones " + std::to_string(tones)); NptFaces(base, count); }
}
