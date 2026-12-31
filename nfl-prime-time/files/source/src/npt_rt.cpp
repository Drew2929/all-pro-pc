// NFL Prime Time: real ray tracing. The game's own objects, bones and camera of each frame are collected on the CPU side
// (hooks in uniform_atlas.cpp, frame_swap.cpp), built into ray tracing structures (DXR 1.1) and the finished picture is lit
// with rays before the TV overlays go on top (vtable hook on the presenter's RefreshGuestOutputImpl). No game file is changed.
#include "npt_rt.h"
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <deque>
#include <filesystem>
#include <fstream>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>
#include <rex/cvar.h>
#include <rex/filesystem.h>
#include <rex/logging/macros.h>
#include <rex/memory/utils.h>
#include <rex/ppc.h>
#include <rex/runtime.h>
#include <rex/system/function_dispatcher.h>
#include <rex/system/thread_state.h>
#include <rex/system/interfaces/graphics.h>
#include <rex/system/kernel_state.h>
#include <rex/ui/d3d12/d3d12_presenter.h>
#include <rex/ui/d3d12/d3d12_provider.h>
#include <windows.h>
#include <tlhelp32.h>
#include "guest_probe.h"
#include "npt_rt_trace.h"
#include "npt_rt_time.h"
#include "npt_rt_soft.h"
#include "npt_rt_final.h"

REXCVAR_DECLARE(std::string, npt_test_dir);
REXCVAR_DEFINE_INT32(npt_rt, 0, "NPT", "Ray tracing: 0 off, 1 on, 2 high, 3 path tracing (more bounces)");
REXCVAR_DEFINE_DOUBLE(npt_rt_light, 0.85, "NPT", "Ray tracing: strength of bounced light and contact shade (0-1)");
REXCVAR_DEFINE_DOUBLE(npt_rt_shadow, 0.92, "NPT", "Ray tracing: strength of the sun shadows of players (0-1)");
REXCVAR_DEFINE_DOUBLE(npt_rt_mirror, 1.0, "NPT", "Ray tracing: strength of helmet reflections (0-1)");
REXCVAR_DEFINE_INT32(npt_grass, 0, "NPT", "Standing grass blades on the field (0 off, 1 on); works with ray tracing off too");
REXCVAR_DEFINE_INT32(npt_clean, 1, "NPT", "Take the picture before the menus go on it, so no grass lands on them (0 off, 1 on)");
REXCVAR_DEFINE_INT32(npt_rt_view, 0, "NPT", "Ray tracing test view: 1 light, 2 shadow, 3 surface, 4 all light");

int SunPositionCovered();
using Microsoft::WRL::ComPtr;
namespace {
auto* Mem() { return rex::system::kernel_memory(); }
const uint8_t* B(uint32_t p) { return Mem()->TranslateVirtual<const uint8_t*>(p); }
uint32_t U(uint32_t p) { return rex::memory::load_and_swap<uint32_t>(B(p)); }
float F(uint32_t p) { uint32_t v = U(p); float f; std::memcpy(&f, &v, 4); return f; }
uint16_t S(const uint8_t* p) { return uint16_t(p[0] << 8 | p[1]); }

enum Kind : uint32_t { kGround = 1, kPeople = 2, kHelmet = 4, kDynamic = 256 };
struct Shape {              // one of the game's models, read once
  uint32_t check = 0;       // changes when the memory holds something else
  bool use = false, skinned = false, helmet = false, shadow_only = false;
  std::string name;
  uint32_t bones = 0;
  std::vector<float> pos;   // xyz
  std::vector<int8_t> nrm;  // xyz, skinned only
  std::vector<uint8_t> bi, bw;
  std::vector<uint32_t> idx;
  float color[3] = {.25f, .25f, .25f};
  uint32_t kind = 0;
  int slot = -1;            // static ones: place in the big buffers
  uint32_t from = 0, step = 0, points = 0, ix = 0, record = 0, decl = 0;  // a body in memory: its points, and where the game says they are
  float mid[3] = {}, half[3] = {};                            // its points are 16 bit: middle and half size
  std::vector<uint32_t> old, weld;                            // each kept corner's place in memory, and the first corner at the same spot
};
struct Item { std::shared_ptr<Shape> shape; std::array<float, 12> m; };
constexpr uint32_t kMaxV = 600000, kMaxI = 2400000;
struct Vtx { float p[3]; uint32_t n; };
struct Scene {
  std::vector<Item> still;
  std::vector<Vtx> v;
  std::vector<uint32_t> i;
  float vp[16];
  float sun[4];  // direction, 1 = there is a sun
  bool lamp = false;
  bool ok = false;
  bool done = false;
};
struct Draw { uint32_t palette, model; };
struct Mark { uint32_t us, thread, what, model; };
std::vector<Mark> g_marks;
std::atomic<int> g_marking{0};
void MarkIt(uint32_t what, uint32_t model) {
  if (!g_marking) return;
  static std::mutex lock;
  std::lock_guard hold(lock);
  if (g_marks.size() < 20000) g_marks.push_back({uint32_t(std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now().time_since_epoch()).count()), GetCurrentThreadId(), what, model});
}
std::mutex g_lock;
std::vector<Draw> g_draws;
float g_vp[16];
bool g_have_vp = false;
std::atomic<uint32_t> g_device{0};
std::unordered_map<uint32_t, std::shared_ptr<Shape>> g_shapes;
std::mutex g_queue_lock;
std::condition_variable g_queue_new, g_queue_done;
struct Job { std::shared_ptr<Scene> scene; struct One { std::shared_ptr<Shape> shape; std::vector<float> m; std::vector<uint8_t> fresh; }; std::vector<One> people; };
std::deque<std::shared_ptr<Job>> g_jobs;
std::deque<std::shared_ptr<Scene>> g_scenes;
std::atomic<int> g_mode{0};
std::atomic<bool> g_grass_only{false};  // the blades without any new light
std::atomic<bool> g_failed{false};

template <class... A> void Note(const char* format, A... a) {  // test runs only
  const std::string dir = REXCVAR_GET(npt_test_dir);
  if (dir.empty()) return;
  static std::mutex lock;
  std::lock_guard hold(lock);
  if (std::FILE* f = _wfopen((std::filesystem::path(dir) / "rt.txt").c_str(), L"a")) { std::fprintf(f, format, a...); std::fputc('\n', f); std::fclose(f); }
}

std::string Name(uint32_t p) {
  std::string s;
  if (!GuestReadable(p, 128)) return s;
  const uint8_t* b = B(p);
  for (int i = 0; i < 63; ++i) { const uint16_t c = S(b + i * 2); if (!c || c > 126) break; s += char(c); }
  return s;
}
bool Has(const std::string& s, const char* w) { return s.find(w) != std::string::npos; }

uint32_t Check(uint32_t m) {
  uint32_t h = 2166136261u;
  // only the words that say what the model is: others change every frame
  for (int k : {0, 24, 31, 32, 33, 34, 39, 42, 43}) h = (h ^ U(m + k * 4)) * 16777619u, h ^= h >> 15;
  return h ? h : 1;
}

struct Stream { uint32_t stride, bytes, start; };
std::shared_ptr<Shape> Read(uint32_t m) {
  auto s = std::make_shared<Shape>();
  s->check = Check(m);
  s->name = Name(U(m));
  s->bones = U(m + 0x60);
  const uint32_t nd = U(m + 31 * 4), dr = U(m + 32 * 4), ni = U(m + 42 * 4), ix = U(m + 43 * 4), decl = U(m + 39 * 4), mesh = U(m + 34 * 4);
  static const char* kSkip[] = {"F_detail", "mud_overlay", "snow", "Snow", "tarps", "B_ticks", "C_chalk", "D_graphic", "Day", "Night", "Dusk", "sky", "Sky", "pSphere", "crowd", "Crowd",
                                "shadow", "railing", "rail", "flare", "glow", "Glow", "rain", "Rain", "banner", "net", "glass", "Glass", "light_cone", "beam", "cloud", "flag", "divot", "mount"};
  if (s->name == "player_shadow") { s->shadow_only = true; return s; }
  for (const char* k : kSkip) if (Has(s->name, k)) return s;
  if (!nd || nd > 400 || !ni || ni > 400000 || !GuestReadable(dr, nd * 48) || !GuestReadable(ix, ni * 2) || !GuestReadable(decl, 80) || !GuestReadable(mesh, 64)) return s;
  const uint32_t type = U(decl + 12), count = U(mesh + 8), streams = U(mesh + 12) >> 16, q = U(mesh + 16);
  if (!count || count > 65535 || !GuestReadable(q - 8, 0x90)) return s;
  std::vector<Stream> st;
  uint32_t first = 0;
  for (uint32_t a = q - 8; st.size() < streams && a < q + 0x80;) {
    const uint32_t x1 = U(a + 4), x2 = U(a + 8), x3 = U(a + 12), x4 = U(a + 16);
    if (U(a) == 1 && x1 && x1 <= 64 && x4 - x3 == x2 && x3 >= 0x10000u && GuestReadable(x3, x2)) { if (st.empty()) first = a; st.push_back({x1, x2, x3}); a += 20; }
    else a += 4;
  }
  if (st.empty() || st[0].bytes < count * st[0].stride) { if (s->bones == 61) { std::string w; char b[16]; for (int k = -2; k < 34; ++k) std::snprintf(b, sizeof b, " %08X", U(q + k * 4)), w += b; Note("head %08X not read: streams %u of %u:%s", m, uint32_t(st.size()), streams, w.c_str()); } return s; }
  s->pos.resize(count * 3);
  const uint8_t* v = B(st[0].start);
  if (type == 0x2A23B9) {
    if (st[0].stride < 12) return s;
    for (uint32_t i = 0; i < count; ++i) for (int k = 0; k < 3; ++k) { uint32_t w = rex::memory::load_and_swap<uint32_t>(v + i * st[0].stride + k * 4); std::memcpy(&s->pos[i * 3 + k], &w, 4); }
    for (float f : s->pos) if (!(std::fabs(f) < 200000.f)) return s;
  } else if (type == 0x1A215A) {
    float c[3], z[3];
    for (int k = 0; k < 3; ++k) c[k] = F(decl + 16 + k * 4), z[k] = F(decl + 32 + k * 4);
    if (!(z[0] > 0 && z[0] < 5000)) return s;
    for (uint32_t i = 0; i < count; ++i) for (int k = 0; k < 3; ++k) s->pos[i * 3 + k] = int16_t(S(v + i * st[0].stride + k * 2)) / 32767.f * z[k] + c[k];
    const uint8_t* n = nullptr;
    uint32_t ns = 0;
    if (st.size() == 1 && st[0].stride >= 0x18) n = v + 8, ns = st[0].stride;
    else if (st.size() > 1 && st[1].stride >= 0x10 && st[1].bytes >= count * st[1].stride) n = B(st[1].start), ns = st[1].stride;
    const uint32_t tail = st.size() == 1 ? st[0].stride - 8 : ns;
    if (n) {
      s->nrm.resize(count * 3);
      for (uint32_t i = 0; i < count; ++i) for (int k = 0; k < 3; ++k) s->nrm[i * 3 + k] = int8_t(n[i * ns + k * 2]);
    }
    s->bi.assign(count * 4, 0);
    s->bw.assign(count * 4, 0);
    s->skinned = true;
    for (int k = 0; k < 3; ++k) s->mid[k] = c[k], s->half[k] = z[k];
    s->from = st[0].start; s->step = st[0].stride; s->points = count; s->ix = ix;
    s->record = first; s->decl = decl;
    if (n && tail >= 24 && s->bones > 1) {
      const uint8_t* w = n + tail - 8;
      for (uint32_t i = 0; i < count; ++i) for (int k = 0; k < 4; ++k) s->bi[i * 4 + k] = w[i * ns + k] / 3, s->bw[i * 4 + k] = w[i * ns + 4 + k];
    } else {
      for (uint32_t i = 0; i < count; ++i) s->bw[i * 4] = 255;
    }
  } else return s;
  // the two full bodies carry every optional piece of gear: head (or not), chest, neck, trousers, arms, hands, calves, shoes are taken; heads come whole
  const bool player = s->name == "player" && nd > 100;
  // the towels (tools/equipment/towel.py) are six draws more, from 44 / 41 on: the lists below count without it
  const bool lo = nd == 124 || nd == 130, towel = nd == 130 || nd == 134;
  const uint32_t towel_at = lo ? 44 : 41;
  static const uint8_t kLo[] = {0, 3, 6, 7, 62, 53, 108, 59, 114, 60, 115}, kHi[] = {0, 4, 6, 58, 47, 99, 109, 115, 111, 117};
  const uint8_t* ib = B(ix);
  std::vector<uint8_t> mapped(count, 0);
  if (s->skinned) {
    static std::unordered_map<uint32_t, bool> told;
    const uint32_t key = nd * 7919 + ni + s->bones;
    if (!told[key]) {
      told[key] = true;
      Note("body %s bones %u draws %u points %u indices %u", s->name.c_str(), s->bones, nd, count, ni);
      if (nd > 8 && nd < 100)
        for (uint32_t d = 0; d < nd; ++d) {
          float lo_[3] = {1e9f, 1e9f, 1e9f}, hi_[3] = {-1e9f, -1e9f, -1e9f};
          const uint32_t a = U(dr + d * 48 + 20), n = U(dr + d * 48 + 24);
          for (uint32_t i = a; i < a + n && i < count; ++i) for (int k = 0; k < 3; ++k) lo_[k] = std::min(lo_[k], s->pos[i * 3 + k]), hi_[k] = std::max(hi_[k], s->pos[i * 3 + k]);
          Note("     %u: %u indices, points %u+%u, x %.0f..%.0f y %.0f..%.0f z %.0f..%.0f", d, U(dr + d * 48 + 8), a, n, lo_[0], hi_[0], lo_[1], hi_[1], lo_[2], hi_[2]);
        }
    }
  }
  for (uint32_t d = 0; d < nd; ++d) {
    uint32_t r[12];
    for (int k = 0; k < 12; ++k) r[k] = U(dr + d * 48 + k * 4);
    if (r[0] != 6 || uint64_t(r[1]) + r[2] > ni || uint64_t(r[5]) + r[6] > count) continue;
    if (player && towel && d >= towel_at && d < towel_at + 6) continue;
    const uint32_t e = player && towel && d > towel_at ? d - 6 : d;
    if (player && !(lo ? std::find(std::begin(kLo), std::end(kLo), e) != std::end(kLo) : std::find(std::begin(kHi), std::end(kHi), e) != std::end(kHi))) continue;
    if (s->bones == 61 && s->name == "player" && d > 1 && !(d == 2 && r[2] == 387)) continue;  // a head: skin, neck and scalp; hair and beard are see-through shells
    if (s->skinned && r[7] && GuestReadable(r[7], 8)) {  // this draw's own list of bones
      const uint32_t c = U(r[7]) & 0xFF, list = U(r[7] + 4);
      if (c && GuestReadable(list, c * 4))
        for (uint32_t i = r[5]; i < r[5] + r[6]; ++i) if (!mapped[i]) { mapped[i] = 1; for (int k = 0; k < 4; ++k) s->bi[i * 4 + k] = uint8_t(std::min(U(list + std::min<uint32_t>(s->bi[i * 4 + k], c - 1) * 4), 255u)); }
    }
    uint32_t a = 0, b = 0; int n = 0;
    for (uint32_t i = r[1]; i < r[1] + r[2]; ++i) {
      const uint32_t c = S(ib + i * 2);
      if (c == 0xFFFF || c >= count) { n = 0; continue; }
      if (++n > 2 && a != b && b != c && a != c) { if (n & 1) s->idx.insert(s->idx.end(), {a, b, c}); else s->idx.insert(s->idx.end(), {b, a, c}); }
      a = b; b = c;
    }
  }
  if (s->idx.size() < 3) return s;
  {  // keep only the corners in use (a player carries every optional piece of gear)
    std::vector<uint32_t> to(count, ~0u);
    uint32_t n = 0;
    for (uint32_t& i : s->idx) { if (to[i] == ~0u) to[i] = n++; i = to[i]; }
    if (s->bones == 61 && s->skinned) { s->old.assign(n, 0); for (uint32_t i = 0; i < count; ++i) if (to[i] != ~0u) s->old[to[i]] = i; }
    std::vector<float> pos(n * 3);
    std::vector<int8_t> nrm(s->nrm.empty() ? 0 : n * 3);
    std::vector<uint8_t> bi(s->bi.empty() ? 0 : n * 4), bw(bi.size());
    for (uint32_t i = 0; i < count; ++i) {
      const uint32_t t = to[i];
      if (t == ~0u) continue;
      for (int k = 0; k < 3; ++k) { pos[t * 3 + k] = s->pos[i * 3 + k]; if (!nrm.empty()) nrm[t * 3 + k] = s->nrm[i * 3 + k]; }
      if (!bi.empty()) for (int k = 0; k < 4; ++k) bi[t * 4 + k] = s->bi[i * 4 + k], bw[t * 4 + k] = s->bw[i * 4 + k];
    }
    s->pos.swap(pos); s->nrm.swap(nrm); s->bi.swap(bi); s->bw.swap(bw);
    if (!s->old.empty()) {
      std::map<std::array<int, 3>, uint32_t> spot;
      s->weld.resize(n);
      for (uint32_t i = 0; i < n; ++i) s->weld[i] = spot.emplace(std::array<int, 3>{int(std::lround(s->pos[i * 3] * 200)), int(std::lround(s->pos[i * 3 + 1] * 200)), int(std::lround(s->pos[i * 3 + 2] * 200))}, i).first->second;
    }
  }
  if (Has(s->name, "grass") || Has(s->name, "Grass")) s->kind = kGround, s->color[0] = .10f, s->color[1] = .15f, s->color[2] = .055f;
  else if (Has(s->name, "seating")) s->color[0] = .20f, s->color[1] = .18f, s->color[2] = .18f;
  s->helmet = Has(s->name, "helmet");
  if (!s->skinned && s->bones > 60) return s;
  s->use = true;
  return s;
}

// ---- worker: bones into place
// A face moves: the game writes a head's points anew every frame. From the copy taken with the frame come its points and,
// as the stored directions stay behind, the directions of its surface.
void Face(const Shape& s, const std::vector<uint8_t>& fresh, std::vector<float>& pos, std::vector<int8_t>& nrm) {
  const uint32_t n = uint32_t(s.old.size());
  float mid[3], half[3];
  std::memcpy(mid, fresh.data(), 12); std::memcpy(half, fresh.data() + 12, 12);
  const uint8_t* v = fresh.data() + 24;
  pos.resize(n * 3);
  for (uint32_t i = 0; i < n; ++i) for (int k = 0; k < 3; ++k) pos[i * 3 + k] = int16_t(S(v + size_t(s.old[i]) * s.step + k * 2)) / 32767.f * half[k] + mid[k];
  std::vector<float> sum(n * 3, 0.f);
  for (size_t t = 0; t + 2 < s.idx.size(); t += 3) {
    const float *a = &pos[s.idx[t] * 3], *b = &pos[s.idx[t + 1] * 3], *c = &pos[s.idx[t + 2] * 3];
    const float u[3] = {b[0] - a[0], b[1] - a[1], b[2] - a[2]}, w[3] = {c[0] - a[0], c[1] - a[1], c[2] - a[2]};
    const float g[3] = {u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]};
    for (int k = 0; k < 3; ++k) { float* to = &sum[s.weld[s.idx[t + k]] * 3]; for (int j = 0; j < 3; ++j) to[j] += g[j]; }
  }
  nrm.assign(n * 3, 0);
  for (uint32_t i = 0; i < n; ++i) {
    const float* g = &sum[s.weld[i] * 3];
    const float l = std::sqrt(g[0] * g[0] + g[1] * g[1] + g[2] * g[2]);
    if (l > 0) for (int k = 0; k < 3; ++k) nrm[i * 3 + k] = int8_t(std::lround(g[k] / l * 127));
  }
}
void Skin(Scene& scene, const Shape& s, const std::vector<float>& m, const std::vector<uint8_t>& fresh) {
  std::vector<float> own_pos;
  std::vector<int8_t> own_nrm;
  if (!fresh.empty()) Face(s, fresh, own_pos, own_nrm);
  const std::vector<float>& from_pos = fresh.empty() ? s.pos : own_pos;
  const std::vector<int8_t>& from_nrm = fresh.empty() ? s.nrm : own_nrm;
  const uint32_t base = uint32_t(scene.v.size()), n = uint32_t(s.pos.size() / 3), nb = uint32_t(m.size() / 12), tag = (s.helmet ? 1u << 24 : 0u) | (s.bones == 61 && !s.old.empty() ? 2u << 24 : 0u);  // 2: a face
  scene.v.resize(base + n);
  Vtx* out = scene.v.data() + base;
  for (uint32_t i = 0; i < n; ++i) {
    float M[12] = {};
    for (int k = 0; k < 4; ++k) {
      const uint8_t w = s.bw[i * 4 + k];
      if (!w) continue;
      const float f = w / 255.f, *b = &m[std::min<uint32_t>(s.bi[i * 4 + k], nb - 1) * 12];
      for (int j = 0; j < 12; ++j) M[j] += b[j] * f;
    }
    const float* p = &from_pos[i * 3];
    for (int k = 0; k < 3; ++k) out[i].p[k] = M[k * 4] * p[0] + M[k * 4 + 1] * p[1] + M[k * 4 + 2] * p[2] + M[k * 4 + 3];
    uint32_t packed = tag;
    if (!from_nrm.empty()) {
      const int8_t* q = &from_nrm[i * 3];
      for (int k = 0; k < 3; ++k) packed |= uint32_t(uint8_t(int8_t(std::clamp(M[k * 4] * q[0] + M[k * 4 + 1] * q[1] + M[k * 4 + 2] * q[2], -127.f, 127.f)))) << (k * 8);
    } else packed |= 127u << 8;
    out[i].n = packed;
  }
  const size_t at = scene.i.size();
  scene.i.resize(at + s.idx.size());
  for (size_t k = 0; k < s.idx.size(); ++k) scene.i[at + k] = s.idx[k] + base;
}
void Worker() {
  for (;;) {
    std::shared_ptr<Job> job;
    {
      std::unique_lock lock(g_queue_lock);
      g_queue_new.wait(lock, [] { return !g_jobs.empty(); });
      job = g_jobs.front();
      g_jobs.pop_front();
    }
    for (const auto& o : job->people) if (job->scene->v.size() + o.shape->pos.size() / 3 <= kMaxV && job->scene->i.size() + o.shape->idx.size() <= kMaxI) Skin(*job->scene, *o.shape, o.m, o.fresh);
    {
      std::lock_guard lock(g_queue_lock);
      job->scene->done = true;
    }
    g_queue_done.notify_all();
  }
}
bool Invert(const float* m, float* o) {
  double a[4][8];
  for (int r = 0; r < 4; ++r) for (int c = 0; c < 8; ++c) a[r][c] = c < 4 ? m[r * 4 + c] : (c - 4 == r);
  for (int i = 0; i < 4; ++i) {
    int p = i;
    for (int r = i + 1; r < 4; ++r) if (std::fabs(a[r][i]) > std::fabs(a[p][i])) p = r;
    if (std::fabs(a[p][i]) < 1e-12) return false;
    std::swap(a[p], a[i]);
    const double d = a[i][i];
    for (double& x : a[i]) x /= d;
    for (int r = 0; r < 4; ++r) if (r != i) { const double f = a[r][i]; for (int c = 0; c < 8; ++c) a[r][c] -= f * a[i][c]; }
  }
  for (int r = 0; r < 4; ++r) for (int c = 0; c < 4; ++c) o[r * 4 + c] = float(a[r][c + 4]);
  return true;
}

// ---- graphics side
constexpr int kFrames = 3;
constexpr uint32_t kMaxInst = 400;
struct Inst { uint32_t ib, vb, flags; float gloss; float color[3]; float pad; float m[12]; };
struct Consts { float vp[16], inv[16], old_vp[16], eye[4], sun[4], power[4], more[4]; uint32_t full[2], low[2], frame, rays, bounces, flags; };
struct Frame {
  ComPtr<ID3D12CommandAllocator> alloc;
  ComPtr<ID3D12Resource> v, i, inst, tlas_in, cb, time;
  uint8_t *vp = nullptr, *ip = nullptr, *instp = nullptr, *tlasp = nullptr, *cbp = nullptr;
  UINT64 fence = 0;
  std::vector<ComPtr<ID3D12Resource>> hold;
};
struct Tracer {
  ComPtr<ID3D12Device5> dev;
  ID3D12CommandQueue* queue = nullptr;
  ComPtr<ID3D12GraphicsCommandList4> list;
  ComPtr<ID3D12Fence> fence;
  HANDLE event = nullptr;
  UINT64 next = 1;
  Frame f[kFrames];
  ComPtr<ID3D12RootSignature> root;
  ComPtr<ID3D12PipelineState> trace, time, soft, last;
  ComPtr<ID3D12DescriptorHeap> heap;
  UINT step = 0;
  ComPtr<ID3D12Resource> dyn_blas, tlas, scratch, color, out, img[9];  // 0 raw, 1 mirror, 2 guide, 3 guide old, 4 hist, 5 hist old, 6 len, 7 len old, 8 soft
  ComPtr<ID3D12Resource> snow, snow_up;
  ComPtr<ID3D12Resource> clean;  // the picture before the game's menus and boards went on it (CleanPicture)
  uint32_t clean_w = 0, clean_h = 0;
  uint32_t w = 0, h = 0, lw = 0, lh = 0, frame = 0;
  float old_vp[16] = {}, old_eye[3] = {};
  bool history = false;
  ComPtr<ID3D12Resource> sv, si;  // still shapes
  uint8_t *svp = nullptr, *sip = nullptr;
  uint32_t sv_used = 0, si_used = 0;
  struct Slot { ComPtr<ID3D12Resource> blas; uint32_t vb, ib, nv, ni; bool built = false; std::weak_ptr<Shape> owner; };
  std::vector<Slot> slots;
  ComPtr<ID3D12QueryHeap> clock;
  double hz = 1;
  bool ready = false;
};
Tracer g_t;
std::atomic<float> g_gpu_ms{0}, g_cpu_ms{0};
std::atomic<int> g_seen_people{0}, g_seen_still{0};

ComPtr<ID3D12Resource> Buffer(UINT64 size, D3D12_HEAP_TYPE type, D3D12_RESOURCE_STATES state, D3D12_RESOURCE_FLAGS flags = D3D12_RESOURCE_FLAG_NONE) {
  D3D12_HEAP_PROPERTIES hp{type};
  D3D12_RESOURCE_DESC d{};
  d.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
  d.Width = size;
  d.Height = d.DepthOrArraySize = d.MipLevels = 1;
  d.SampleDesc.Count = 1;
  d.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
  d.Flags = flags;
  ComPtr<ID3D12Resource> r;
  if (FAILED(g_t.dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &d, state, nullptr, IID_PPV_ARGS(&r)))) g_failed = true;
  return r;
}
ComPtr<ID3D12Resource> Picture(uint32_t w, uint32_t h, DXGI_FORMAT f) {
  D3D12_HEAP_PROPERTIES hp{D3D12_HEAP_TYPE_DEFAULT};
  D3D12_RESOURCE_DESC d{};
  d.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
  d.Width = w;
  d.Height = h;
  d.DepthOrArraySize = d.MipLevels = 1;
  d.Format = f;
  d.SampleDesc.Count = 1;
  d.Flags = D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
  ComPtr<ID3D12Resource> r;
  if (FAILED(g_t.dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &d, D3D12_RESOURCE_STATE_UNORDERED_ACCESS, nullptr, IID_PPV_ARGS(&r)))) g_failed = true;
  return r;
}
void Barrier(ID3D12Resource* r, D3D12_RESOURCE_STATES a, D3D12_RESOURCE_STATES b) {
  D3D12_RESOURCE_BARRIER x{};
  x.Transition = {r, D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES, a, b};
  if (a != b) g_t.list->ResourceBarrier(1, &x);
}
void Wait(ID3D12Resource* r = nullptr) {
  D3D12_RESOURCE_BARRIER x{};
  x.Type = D3D12_RESOURCE_BARRIER_TYPE_UAV;
  x.UAV.pResource = r;
  g_t.list->ResourceBarrier(1, &x);
}
bool Start(const rex::ui::d3d12::D3D12Provider& provider) {
  Tracer& t = g_t;
  if (FAILED(provider.GetDevice()->QueryInterface(IID_PPV_ARGS(&t.dev)))) return false;
  D3D12_FEATURE_DATA_D3D12_OPTIONS5 o{};
  if (FAILED(t.dev->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS5, &o, sizeof o)) || o.RaytracingTier < D3D12_RAYTRACING_TIER_1_1) { Note("this card has no ray tracing 1.1"); return false; }
  t.queue = provider.GetDirectQueue();
  if (FAILED(t.dev->CreateRootSignature(0, g_trace, sizeof g_trace, IID_PPV_ARGS(&t.root)))) { Note("root signature"); return false; }
  auto pipe = [&](const void* code, size_t n, ComPtr<ID3D12PipelineState>& p) { D3D12_COMPUTE_PIPELINE_STATE_DESC d{}; d.pRootSignature = t.root.Get(); d.CS = {code, n}; const HRESULT hr = t.dev->CreateComputePipelineState(&d, IID_PPV_ARGS(&p)); if (FAILED(hr)) Note("pipeline %08X", uint32_t(hr)); return SUCCEEDED(hr); };
  if (!pipe(g_trace, sizeof g_trace, t.trace) || !pipe(g_time, sizeof g_time, t.time) || !pipe(g_soft, sizeof g_soft, t.soft) || !pipe(g_final, sizeof g_final, t.last)) return false;
  for (Frame& f : t.f) {
    if (FAILED(t.dev->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, IID_PPV_ARGS(&f.alloc)))) return false;
    auto map = [&](ComPtr<ID3D12Resource>& r, uint8_t*& p, UINT64 n) { r = Buffer(n, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ); if (r) r->Map(0, nullptr, reinterpret_cast<void**>(&p)); };
    map(f.v, f.vp, kMaxV * sizeof(Vtx));
    map(f.i, f.ip, kMaxI * 4ull);
    map(f.inst, f.instp, kMaxInst * sizeof(Inst));
    map(f.tlas_in, f.tlasp, kMaxInst * sizeof(D3D12_RAYTRACING_INSTANCE_DESC));
    map(f.cb, f.cbp, 1024);
    f.time = Buffer(16, D3D12_HEAP_TYPE_READBACK, D3D12_RESOURCE_STATE_COPY_DEST);
  }
  if (FAILED(t.dev->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, t.f[0].alloc.Get(), nullptr, IID_PPV_ARGS(&t.list)))) return false;
  t.list->Close();
  if (FAILED(t.dev->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&t.fence)))) return false;
  t.event = CreateEventW(nullptr, FALSE, FALSE, nullptr);
  D3D12_DESCRIPTOR_HEAP_DESC hd{D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV, 12 * 8 * kFrames, D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE};
  if (FAILED(t.dev->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&t.heap)))) return false;
  t.step = t.dev->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
  t.sv = Buffer(48ull << 20, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
  t.si = Buffer(48ull << 20, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
  if (g_failed) return false;
  t.sv->Map(0, nullptr, reinterpret_cast<void**>(&t.svp));
  t.si->Map(0, nullptr, reinterpret_cast<void**>(&t.sip));
  D3D12_QUERY_HEAP_DESC qd{D3D12_QUERY_HEAP_TYPE_TIMESTAMP, 2 * kFrames};
  t.dev->CreateQueryHeap(&qd, IID_PPV_ARGS(&t.clock));
  UINT64 hz = 1;
  t.queue->GetTimestampFrequency(&hz);
  t.hz = double(hz);
  D3D12_RAYTRACING_GEOMETRY_DESC g{};
  g.Flags = D3D12_RAYTRACING_GEOMETRY_FLAG_OPAQUE;
  g.Triangles = {0, DXGI_FORMAT_R32_UINT, DXGI_FORMAT_R32G32B32_FLOAT, kMaxI, kMaxV, 0, {0, sizeof(Vtx)}};
  D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_INPUTS in{D3D12_RAYTRACING_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL, D3D12_RAYTRACING_ACCELERATION_STRUCTURE_BUILD_FLAG_PREFER_FAST_BUILD, 1, D3D12_ELEMENTS_LAYOUT_ARRAY};
  in.pGeometryDescs = &g;
  D3D12_RAYTRACING_ACCELERATION_STRUCTURE_PREBUILD_INFO a{}, b{};
  t.dev->GetRaytracingAccelerationStructurePrebuildInfo(&in, &a);
  D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_INPUTS tin{D3D12_RAYTRACING_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL, D3D12_RAYTRACING_ACCELERATION_STRUCTURE_BUILD_FLAG_PREFER_FAST_TRACE, kMaxInst, D3D12_ELEMENTS_LAYOUT_ARRAY};
  t.dev->GetRaytracingAccelerationStructurePrebuildInfo(&tin, &b);
  t.dyn_blas = Buffer(a.ResultDataMaxSizeInBytes, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_RAYTRACING_ACCELERATION_STRUCTURE, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
  t.tlas = Buffer(b.ResultDataMaxSizeInBytes, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_RAYTRACING_ACCELERATION_STRUCTURE, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
  t.scratch = Buffer(std::max(a.ScratchDataSizeInBytes, b.ScratchDataSizeInBytes) + (32ull << 20), D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
  Note("ready (dynamic structure %u MB)", uint32_t(a.ResultDataMaxSizeInBytes >> 20));
  return !g_failed;
}
// Madden 17's snow (tools/snow_tile.py, from his own game): laid on the field where the game has its plain grey snow.
void SnowTile() {
  Tracer& t = g_t;
  static bool tried = false;
  if (tried) return;
  tried = true;
  constexpr uint32_t kSize = 512, kMips = 10;
  std::ifstream in(rex::filesystem::GetExecutableFolder() / "data" / "rt" / "snow.rgba", std::ios::binary);
  std::vector<char> b((std::istreambuf_iterator<char>(in)), {});
  size_t need = 0;
  for (uint32_t m = 0; m < kMips; ++m) need += size_t(kSize >> m) * (kSize >> m) * 4;
  if (b.size() < need) return;
  D3D12_HEAP_PROPERTIES hp{D3D12_HEAP_TYPE_DEFAULT};
  D3D12_RESOURCE_DESC d{};
  d.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
  d.Width = d.Height = kSize;
  d.DepthOrArraySize = 1;
  d.MipLevels = kMips;
  d.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
  d.SampleDesc.Count = 1;
  if (FAILED(t.dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &d, D3D12_RESOURCE_STATE_COPY_DEST, nullptr, IID_PPV_ARGS(&t.snow)))) return;
  D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp[kMips];
  UINT64 total = 0;
  t.dev->GetCopyableFootprints(&d, 0, kMips, 0, fp, nullptr, nullptr, &total);
  t.snow_up = Buffer(total, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
  uint8_t* to = nullptr;
  if (!t.snow_up || FAILED(t.snow_up->Map(0, nullptr, reinterpret_cast<void**>(&to)))) { t.snow.Reset(); return; }
  size_t at = 0;
  for (uint32_t m = 0; m < kMips; ++m) {
    const uint32_t n = kSize >> m;
    for (uint32_t y = 0; y < n; ++y, at += n * 4) std::memcpy(to + fp[m].Offset + size_t(y) * fp[m].Footprint.RowPitch, b.data() + at, n * 4);
    D3D12_TEXTURE_COPY_LOCATION dst{t.snow.Get(), D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX}, src{t.snow_up.Get(), D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT};
    dst.SubresourceIndex = m;
    src.PlacedFootprint = fp[m];
    t.list->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
  }
  t.snow_up->Unmap(0, nullptr);
  Barrier(t.snow.Get(), D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
  Note("snow tile loaded");
}
void Sizes(ID3D12Resource* image) {
  Tracer& t = g_t;
  const auto d = image->GetDesc();
  const uint32_t w = uint32_t(d.Width), h = d.Height;
  // about 1.5 million first rays at most: half size at 4K, a bit more than half below
  uint32_t lw = w / 2, lh = h / 2;
  if (w <= 2600) lw = w * 2 / 3, lh = h * 2 / 3;
  if (g_mode == 1 && lw > 1600) lh = lh * 1600 / lw, lw = 1600;
  if (t.w == w && t.h == h && t.lw == lw && t.lh == lh) return;
  t.w = w; t.h = h; t.lw = lw; t.lh = lh;
  for (Frame& f : t.f) { for (auto& r : t.img) if (r) f.hold.push_back(r); if (t.color) f.hold.push_back(t.color); if (t.out) f.hold.push_back(t.out); }
  for (int i = 0; i < 9; ++i) t.img[i] = Picture(lw, lh, i == 6 || i == 7 ? DXGI_FORMAT_R8_UNORM : DXGI_FORMAT_R16G16B16A16_FLOAT);
  t.out = Picture(w, h, DXGI_FORMAT_R10G10B10A2_UNORM);
  t.history = false;
  Note("picture %ux%u, rays %ux%u", w, h, lw, lh);
}

bool g_clean_now = false;  // graphics thread: g_t.clean belongs to the picture being finished
bool Light(ID3D12Resource* image, Scene& scene) {
  Tracer& t = g_t;
  if (!t.dev && !(t.ready = Start(*static_cast<const rex::ui::d3d12::D3D12Provider*>(rex::Runtime::instance()->graphics_system()->provider())))) { g_failed = true; return false; }
  if (!t.ready || g_failed) return false;
  Sizes(image);
  float part[6] = {};
  auto clock = std::chrono::steady_clock::now();
  auto lap = [&](int k) { const auto now = std::chrono::steady_clock::now(); part[k] = std::chrono::duration<float, std::milli>(now - clock).count(); clock = now; };
  const int fi = t.frame % kFrames;
  Frame& f = t.f[fi];
  if (t.fence->GetCompletedValue() < f.fence) { t.fence->SetEventOnCompletion(f.fence, t.event); WaitForSingleObject(t.event, 1000); }
  lap(0);
  f.hold.clear();
  if (f.fence) { UINT64* q = nullptr; if (SUCCEEDED(f.time->Map(0, nullptr, reinterpret_cast<void**>(&q)))) { g_gpu_ms = float((q[1] - q[0]) * 1000.0 / t.hz); D3D12_RANGE none{}; f.time->Unmap(0, &none); } }
  f.alloc->Reset();
  t.list->Reset(f.alloc.Get(), nullptr);
  auto* L = t.list.Get();
  L->EndQuery(t.clock.Get(), D3D12_QUERY_TYPE_TIMESTAMP, fi * 2);
  const uint32_t nv = std::min<uint32_t>(uint32_t(scene.v.size()), kMaxV);
  const uint32_t ni = nv == scene.v.size() && scene.i.size() <= kMaxI ? uint32_t(scene.i.size()) : 0;
  if (nv) std::memcpy(f.vp, scene.v.data(), nv * sizeof(Vtx));
  if (ni) std::memcpy(f.ip, scene.i.data(), ni * 4ull);
  lap(1);
  // still shapes: new ones get a place and are built, a few per frame
  int build = 24;
  UINT64 scratch = 0;
  const UINT64 scratch_size = t.scratch->GetDesc().Width;
  std::vector<int> used(scene.still.size(), -1);
  bool full = false;
  for (size_t k = 0; k < scene.still.size(); ++k) {
    Shape& s = *scene.still[k].shape;
    if (s.slot >= 0 && s.slot < int(t.slots.size()) && t.slots[s.slot].owner.lock().get() == &s) { if (t.slots[s.slot].built) used[k] = s.slot; continue; }
    if (build <= 0) continue;
    const uint32_t v = uint32_t(s.pos.size() / 3), n = uint32_t(s.idx.size());
    if ((t.sv_used + v) * 12ull > (48ull << 20) || (t.si_used + n) * 4ull > (48ull << 20)) { full = true; break; }
    std::memcpy(t.svp + t.sv_used * 12ull, s.pos.data(), v * 12ull);
    std::memcpy(t.sip + t.si_used * 4ull, s.idx.data(), n * 4ull);
    Tracer::Slot slot;
    slot.vb = t.sv_used; slot.ib = t.si_used; slot.nv = v; slot.ni = n; slot.owner = scene.still[k].shape;
    t.sv_used += v; t.si_used += n;
    D3D12_RAYTRACING_GEOMETRY_DESC g{};
    g.Flags = D3D12_RAYTRACING_GEOMETRY_FLAG_OPAQUE;
    g.Triangles = {0, DXGI_FORMAT_R32_UINT, DXGI_FORMAT_R32G32B32_FLOAT, n, v, t.si->GetGPUVirtualAddress() + slot.ib * 4ull, {t.sv->GetGPUVirtualAddress() + slot.vb * 12ull, 12}};
    D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_DESC bd{};
    bd.Inputs = {D3D12_RAYTRACING_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL, D3D12_RAYTRACING_ACCELERATION_STRUCTURE_BUILD_FLAG_PREFER_FAST_TRACE, 1, D3D12_ELEMENTS_LAYOUT_ARRAY};
    bd.Inputs.pGeometryDescs = &g;
    D3D12_RAYTRACING_ACCELERATION_STRUCTURE_PREBUILD_INFO a{};
    t.dev->GetRaytracingAccelerationStructurePrebuildInfo(&bd.Inputs, &a);
    if (scratch + a.ScratchDataSizeInBytes > scratch_size) { t.sv_used = slot.vb; t.si_used = slot.ib; break; }
    slot.blas = Buffer(a.ResultDataMaxSizeInBytes, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_RAYTRACING_ACCELERATION_STRUCTURE, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    if (g_failed) break;
    bd.DestAccelerationStructureData = slot.blas->GetGPUVirtualAddress();
    bd.ScratchAccelerationStructureData = t.scratch->GetGPUVirtualAddress() + scratch;
    scratch += (a.ScratchDataSizeInBytes + 255) & ~255ull;
    L->BuildRaytracingAccelerationStructure(&bd, 0, nullptr);
    slot.built = true;
    s.slot = int(t.slots.size());
    t.slots.push_back(std::move(slot));
    used[k] = s.slot;
    --build;
  }
  if (full) {  // another stadium: start the shelf again next frame
    for (Frame& x : t.f) for (auto& s : t.slots) if (s.blas) x.hold.push_back(s.blas);
    t.slots.clear();
    t.sv_used = t.si_used = 0;
    std::fill(used.begin(), used.end(), -1);
    t.history = false;
  }
  Wait();
  auto* inst = reinterpret_cast<Inst*>(f.instp);
  auto* top = reinterpret_cast<D3D12_RAYTRACING_INSTANCE_DESC*>(f.tlasp);
  uint32_t count = 0;
  if (ni) {
    D3D12_RAYTRACING_GEOMETRY_DESC g{};
    g.Flags = D3D12_RAYTRACING_GEOMETRY_FLAG_OPAQUE;
    g.Triangles = {0, DXGI_FORMAT_R32_UINT, DXGI_FORMAT_R32G32B32_FLOAT, ni, nv, f.i->GetGPUVirtualAddress(), {f.v->GetGPUVirtualAddress(), sizeof(Vtx)}};
    D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_DESC bd{};
    bd.Inputs = {D3D12_RAYTRACING_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL, D3D12_RAYTRACING_ACCELERATION_STRUCTURE_BUILD_FLAG_PREFER_FAST_BUILD, 1, D3D12_ELEMENTS_LAYOUT_ARRAY};
    bd.Inputs.pGeometryDescs = &g;
    bd.DestAccelerationStructureData = t.dyn_blas->GetGPUVirtualAddress();
    bd.ScratchAccelerationStructureData = t.scratch->GetGPUVirtualAddress();
    L->BuildRaytracingAccelerationStructure(&bd, 0, nullptr);
    Wait();
    inst[count] = {0, 0, kDynamic | kPeople, 0, {.3f, .3f, .3f}, 0, {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0}};
    top[count] = {{{1, 0, 0, 0}, {0, 1, 0, 0}, {0, 0, 1, 0}}, count, 2, 0, D3D12_RAYTRACING_INSTANCE_FLAG_TRIANGLE_CULL_DISABLE, t.dyn_blas->GetGPUVirtualAddress()};
    ++count;
  }
  for (size_t k = 0; k < scene.still.size() && count < kMaxInst; ++k) {
    if (used[k] < 0) continue;
    const Shape& s = *scene.still[k].shape;
    const auto& slot = t.slots[used[k]];
    inst[count] = {slot.ib, slot.vb, s.kind, 0, {s.color[0], s.color[1], s.color[2]}, 0, {}};
    std::memcpy(inst[count].m, scene.still[k].m.data(), 48);
    top[count] = {{}, count, 1, 0, D3D12_RAYTRACING_INSTANCE_FLAG_TRIANGLE_CULL_DISABLE, slot.blas->GetGPUVirtualAddress()};
    std::memcpy(top[count].Transform, scene.still[k].m.data(), 48);
    ++count;
  }
  g_seen_still = int(count);
  g_seen_people = int(ni / 3);
  D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_DESC td{};
  td.Inputs = {D3D12_RAYTRACING_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL, D3D12_RAYTRACING_ACCELERATION_STRUCTURE_BUILD_FLAG_PREFER_FAST_TRACE, count, D3D12_ELEMENTS_LAYOUT_ARRAY};
  td.Inputs.InstanceDescs = f.tlas_in->GetGPUVirtualAddress();
  td.DestAccelerationStructureData = t.tlas->GetGPUVirtualAddress();
  td.ScratchAccelerationStructureData = t.scratch->GetGPUVirtualAddress();
  L->BuildRaytracingAccelerationStructure(&td, 0, nullptr);
  Wait();
  lap(2);
  // constants
  Consts c{};
  std::memcpy(c.vp, scene.vp, 64);
  const bool can = Invert(scene.vp, c.inv);
  // the eye: where the three rows x, y and w are all zero
  {
    const float *a = scene.vp, *b = scene.vp + 4, *d = scene.vp + 12;
    const float n[3] = {b[1] * d[2] - b[2] * d[1], b[2] * d[0] - b[0] * d[2], b[0] * d[1] - b[1] * d[0]};
    const float det = a[0] * n[0] + a[1] * n[1] + a[2] * n[2];
    const float A[3] = {-a[3], -b[3], -d[3]};
    const float m1[3] = {d[1] * a[2] - d[2] * a[1], d[2] * a[0] - d[0] * a[2], d[0] * a[1] - d[1] * a[0]};
    const float m2[3] = {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
    if (std::fabs(det) > 1e-12f) for (int k = 0; k < 3; ++k) c.eye[k] = (A[0] * n[k] + A[1] * m1[k] + A[2] * m2[k]) / det;
  }
  std::memcpy(c.old_vp, t.old_vp, 64);
  std::memcpy(c.more, t.old_eye, 12);
  std::memcpy(c.sun, scene.sun, 16);
  c.power[0] = float(REXCVAR_GET(npt_rt_light));
  c.power[1] = float(REXCVAR_GET(npt_rt_shadow));
  c.power[2] = float(REXCVAR_GET(npt_rt_mirror));
  c.power[3] = 1.0f;
  c.full[0] = t.w; c.full[1] = t.h; c.low[0] = t.lw; c.low[1] = t.lh;
  c.frame = t.frame;
  const int mode = g_mode;
  c.rays = mode >= 3 ? 2 : mode == 2 ? 2 : 1;
  c.bounces = mode >= 3 ? 3 : 1;
  int view = REXCVAR_GET(npt_rt_view);
  if (view == 9) { static const int kTurn[] = {5, 1, 5, 2, 5, 6, 0, 3}; view = kTurn[(GetTickCount64() / 2000) % 8]; }  // tests: each for two seconds
  // the game's own weather words: wetness above 0, 35 F and below = snow
  const bool wet = F(0x84F3F91Cu) > 0.f && !SunPositionCovered(), cold = F(0x84F3F914u) <= 35.f;
  if (wet && cold) SnowTile();
  c.flags = (t.history ? 1u : 0u) | (scene.lamp ? 2u : 0u) | (view ? 4u : 0u) | (wet && !cold ? 8u : 0u) | (wet && cold && t.snow ? 16u : 0u) | (REXCVAR_GET(npt_grass) > 0 ? 32u : 0u) | (g_grass_only ? 64u : 0u);
  std::memcpy(f.cbp, &c, sizeof c);
  // passes
  auto heap = t.heap.Get();
  L->SetDescriptorHeaps(1, &heap);
  L->SetComputeRootSignature(t.root.Get());
  int table = fi * 8;
  auto bind = [&](std::array<ID3D12Resource*, 6> srv, std::array<ID3D12Resource*, 4> uav, uint32_t p0, uint32_t p1, uint32_t p2 = 0) {
    D3D12_CPU_DESCRIPTOR_HANDLE h = heap->GetCPUDescriptorHandleForHeapStart();
    D3D12_GPU_DESCRIPTOR_HANDLE gh = heap->GetGPUDescriptorHandleForHeapStart();
    h.ptr += SIZE_T(table) * 12 * t.step;
    gh.ptr += UINT64(table) * 12 * t.step;
    for (int k = 0; k < 6; ++k, h.ptr += t.step) {
      ID3D12Resource* r = srv[k];
      D3D12_SHADER_RESOURCE_VIEW_DESC d{r ? r->GetDesc().Format : DXGI_FORMAT_R8_UNORM, D3D12_SRV_DIMENSION_TEXTURE2D, D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING};
      d.Texture2D.MipLevels = r ? r->GetDesc().MipLevels : 1;
      t.dev->CreateShaderResourceView(r, &d, h);
    }
    for (int k = 0; k < 6; ++k, h.ptr += t.step) {
      ID3D12Resource* r = k < 4 ? uav[k] : nullptr;
      D3D12_UNORDERED_ACCESS_VIEW_DESC d{r ? r->GetDesc().Format : DXGI_FORMAT_R8_UNORM, D3D12_UAV_DIMENSION_TEXTURE2D};
      t.dev->CreateUnorderedAccessView(r, nullptr, &d, h);
    }
    const uint32_t p[4] = {p0, p1, p2, 0};
    L->SetComputeRoot32BitConstants(0, 4, p, 0);
    L->SetComputeRootConstantBufferView(1, f.cb->GetGPUVirtualAddress());
    L->SetComputeRootShaderResourceView(2, t.tlas->GetGPUVirtualAddress());
    L->SetComputeRootShaderResourceView(3, t.sv->GetGPUVirtualAddress());
    L->SetComputeRootShaderResourceView(4, t.si->GetGPUVirtualAddress());
    L->SetComputeRootShaderResourceView(5, f.v->GetGPUVirtualAddress());
    L->SetComputeRootShaderResourceView(6, f.i->GetGPUVirtualAddress());
    L->SetComputeRootShaderResourceView(7, f.inst->GetGPUVirtualAddress());
    L->SetComputeRootDescriptorTable(8, gh);
    ++table;
  };
  constexpr auto kRead = D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE, kWrite = D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
  const auto kStart = rex::ui::d3d12::D3D12Presenter::kGuestOutputInternalState;
  auto rd = [&](int i) { Barrier(t.img[i].Get(), kWrite, kRead); };
  auto wr = [&](int i) { Barrier(t.img[i].Get(), kRead, kWrite); };
  bool did = false;
  if (can && count) {
    Barrier(image, kStart, kRead);
    const UINT gx = (t.lw + 7) / 8, gy = (t.lh + 7) / 8;
    const bool light = !(c.flags & 64u);
    // 1 rays
    bind({image, nullptr, nullptr, nullptr, nullptr, nullptr}, {t.img[0].Get(), t.img[1].Get(), t.img[2].Get(), nullptr}, 0, 0);
    L->SetPipelineState(t.trace.Get());
    if (light) L->Dispatch(gx, gy, 1);
    Wait();
    // 2 over time
    rd(0); rd(1); rd(2); rd(3); rd(5); rd(7);
    bind({image, t.img[0].Get(), t.img[2].Get(), t.img[5].Get(), t.img[3].Get(), t.img[7].Get()}, {t.img[4].Get(), t.img[6].Get(), nullptr, nullptr}, 0, 0);
    L->SetPipelineState(t.time.Get());
    if (light) L->Dispatch(gx, gy, 1);
    Wait();
    // 3 soft, three steps: 4 -> 8 -> 0 -> 8
    rd(4); rd(6);
    L->SetPipelineState(t.soft.Get());
    bind({image, t.img[4].Get(), t.img[2].Get(), nullptr, nullptr, t.img[6].Get()}, {t.img[8].Get(), nullptr, nullptr, nullptr}, 1, 0);
    if (light) L->Dispatch(gx, gy, 1);
    Wait(); rd(8); wr(0);
    bind({image, t.img[8].Get(), t.img[2].Get(), nullptr, nullptr, t.img[6].Get()}, {t.img[0].Get(), nullptr, nullptr, nullptr}, 2, 0);
    if (light) L->Dispatch(gx, gy, 1);
    Wait(); rd(0); wr(8);
    bind({image, t.img[0].Get(), t.img[2].Get(), nullptr, nullptr, t.img[6].Get()}, {t.img[8].Get(), nullptr, nullptr, nullptr}, 4, 0);
    if (light) L->Dispatch(gx, gy, 1);
    Wait(); rd(8);
    // 4 onto the picture
    const bool clean = g_clean_now && t.clean && t.clean_w == t.w && t.clean_h == t.h;
    if (clean) Barrier(t.clean.Get(), kStart, kRead);
    bind({image, t.img[8].Get(), t.img[2].Get(), t.snow.Get(), clean ? t.clean.Get() : nullptr, t.img[1].Get()}, {nullptr, nullptr, nullptr, t.out.Get()}, 0, uint32_t(view), clean ? 1u : 0u);
    L->SetPipelineState(t.last.Get());
    L->Dispatch((t.w + 7) / 8, (t.h + 7) / 8, 1);
    if (clean) Barrier(t.clean.Get(), kRead, kStart);
    Barrier(t.out.Get(), kWrite, D3D12_RESOURCE_STATE_COPY_SOURCE);
    Barrier(image, kRead, D3D12_RESOURCE_STATE_COPY_DEST);
    L->CopyResource(image, t.out.Get());
    Barrier(image, D3D12_RESOURCE_STATE_COPY_DEST, kStart);
    Barrier(t.out.Get(), D3D12_RESOURCE_STATE_COPY_SOURCE, kWrite);
    for (int i = 0; i < 9; ++i) wr(i);
    std::swap(t.img[2], t.img[3]);
    std::swap(t.img[4], t.img[5]);
    std::swap(t.img[6], t.img[7]);
    std::memcpy(t.old_vp, scene.vp, 64);
    std::memcpy(t.old_eye, c.eye, 12);
    t.history = did = true;
  }
  L->EndQuery(t.clock.Get(), D3D12_QUERY_TYPE_TIMESTAMP, fi * 2 + 1);
  L->ResolveQueryData(t.clock.Get(), D3D12_QUERY_TYPE_TIMESTAMP, fi * 2, 2, f.time.Get(), 0);
  if (FAILED(L->Close())) { g_failed = true; Note("command list error, switched off"); return false; }
  lap(3);
  ID3D12CommandList* lists[] = {L};
  t.queue->ExecuteCommandLists(1, lists);
  lap(4);
  f.fence = t.next++;
  t.queue->Signal(t.fence.Get(), f.fence);
  if (t.frame % 300 == 299) {
    Note("  cpu parts: wait %.2f copy %.2f still %.2f record %.2f send %.2f, vertices %u", part[0], part[1], part[2], part[3], part[4], nv);
    static int listed = 0;
    if (listed++ < 3) for (size_t k = 0, id = ni ? 1 : 0; k < scene.still.size(); ++k) if (used[k] >= 0) Note("   %d %s kind %u triangles %u at %.0f %.0f %.0f", int(id++), scene.still[k].shape->name.c_str(), scene.still[k].shape->kind, uint32_t(scene.still[k].shape->idx.size() / 3), scene.still[k].m[3], scene.still[k].m[7], scene.still[k].m[11]);
  }
  ++t.frame;
  return did;
}

// ---- the presenter hook
using Refresher = std::function<bool(rex::ui::Presenter::GuestOutputRefreshContext&)>;
using RefreshFn = bool (*)(void* self, uint32_t mailbox, uint32_t w, uint32_t h, Refresher refresher, bool& is_8bpc);
// ---- the picture before the menus (Drew, 26 Dec 2026: "the grass outline be on player faces and on the playbook").
// The game draws the field, then its boards and menus over it, and only the finished picture reached us. Now the picture is
// also handed over once in between: at the first menu page of a frame (84683DC0, after the field has been sent) the game's
// own resolve is called and a second "show this" packet goes into its command stream, behind a mark in memory. The
// emulator's call for the marked one never reaches the screen: it is only drawn into g_t.clean. Where the finished picture
// differs from it there is a menu, and no grass and no light goes there.
std::atomic<uint32_t> g_box{0};         // guest memory: +0 the mark, +0x40 the resolve's parameters
uint32_t g_packet[12] = {};             // the game's own fetch constant and show packet, from its last picture
std::atomic<bool> g_have_packet{false}, g_clean_ready{false}, g_scene_ok{false};
bool g_clean_fresh = false;             // graphics thread
std::atomic<int> g_clean_asked{0}, g_clean_got{0};
using RefreshAllFn = bool (*)(void* self, uint32_t w, uint32_t h, uint32_t ax, uint32_t ay, Refresher refresher);
RefreshAllFn g_refresh_all = nullptr;
bool RefreshAll(void* self, uint32_t w, uint32_t h, uint32_t ax, uint32_t ay, Refresher refresher) {
  const uint32_t box = g_box;
  if (!box || !U(box)) return g_refresh_all(self, w, h, ax, ay, std::move(refresher));
  rex::memory::store_and_swap<uint32_t>(Mem()->TranslateVirtual<uint8_t*>(box), 0u);
  { static int told = 0; if (told < 900) ++told, Note("clean: shown to us %ux%u", w, h); }
  Tracer& t = g_t;
  if (!t.ready || g_failed || !w || !h) return true;
  if (!t.clean || t.clean_w != w || t.clean_h != h) {
    if (t.clean) for (Frame& f : t.f) f.hold.push_back(t.clean);
    D3D12_HEAP_PROPERTIES hp{D3D12_HEAP_TYPE_DEFAULT};
    D3D12_RESOURCE_DESC d{};
    d.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
    d.Width = w; d.Height = h; d.DepthOrArraySize = d.MipLevels = 1;
    d.Format = rex::ui::d3d12::D3D12Presenter::kGuestOutputFormat;
    d.SampleDesc.Count = 1;
    d.Flags = D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
    ComPtr<ID3D12Resource> r;
    if (FAILED(t.dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &d, rex::ui::d3d12::D3D12Presenter::kGuestOutputInternalState, nullptr, IID_PPV_ARGS(&r)))) return true;
    t.clean = r; t.clean_w = w; t.clean_h = h;
    Note("clean picture %ux%u", w, h);
  }
  bool is_8bpc = false;
  rex::ui::d3d12::D3D12Presenter::D3D12GuestOutputRefreshContext context(is_8bpc, t.clean.Get());
  g_clean_fresh = refresher(context);
  g_clean_got += g_clean_fresh;
  return true;
}
// the emulator's graphics part reaches the presenter through its import table: that entry becomes ours
bool HookRefreshAll() {
  auto* base = reinterpret_cast<uint8_t*>(GetModuleHandleW(L"rexgpu-xenos.dll"));
  const HMODULE dll = GetModuleHandleW(L"rexruntime.dll");
  void* want = dll ? reinterpret_cast<void*>(GetProcAddress(dll, "?RefreshGuestOutput@Presenter@ui@rex@@QEAA_NIIIIV?$function@$$A6A_NAEAVGuestOutputRefreshContext@Presenter@ui@rex@@@Z@std@@@Z")) : nullptr;
  if (!base || !want) return false;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + reinterpret_cast<const IMAGE_DOS_HEADER*>(base)->e_lfanew);
  const auto dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
  if (!dir.VirtualAddress) return false;
  for (auto* d = reinterpret_cast<const IMAGE_IMPORT_DESCRIPTOR*>(base + dir.VirtualAddress); d->Name; ++d) {
    for (void** e = reinterpret_cast<void**>(base + d->FirstThunk); *e; ++e) {
      if (*e != want) continue;
      DWORD old = 0;
      if (!VirtualProtect(e, sizeof(void*), PAGE_READWRITE, &old)) return false;
      g_refresh_all = reinterpret_cast<RefreshAllFn>(want);
      *e = reinterpret_cast<void*>(&RefreshAll);
      VirtualProtect(e, sizeof(void*), old, &old);
      return true;
    }
  }
  return false;
}
RefreshFn g_refresh = nullptr;
bool Refresh(void* self, uint32_t mailbox, uint32_t w, uint32_t h, Refresher refresher, bool& is_8bpc) {
  MarkIt(3, 0);
  std::shared_ptr<Scene> scene;
  if (g_mode > 0 && !g_failed) {
    std::unique_lock lock(g_queue_lock);
    if (!g_scenes.empty()) {
      scene = g_scenes.front();
      g_scenes.pop_front();
      while (g_scenes.size() > 3) scene = g_scenes.front(), g_scenes.pop_front();
      if (scene->ok) g_queue_done.wait_for(lock, std::chrono::milliseconds(12), [&] { return scene->done; });
    }
  }
  static int n = 0, n_none = 0, n_bad = 0, n_late = 0;
  if (!scene) ++n_none; else if (!scene->ok) ++n_bad; else if (!scene->done) ++n_late;
  if (++n % 300 == 0) Note("refresh %d: no scene %d, no field %d, late %d, failed %d", n, n_none, n_bad, n_late, int(g_failed.load()));
  if (!scene || !scene->ok || !scene->done) { g_t.history = false; return g_refresh(self, mailbox, w, h, std::move(refresher), is_8bpc); }
  g_clean_now = g_clean_fresh;
  g_clean_fresh = false;
  Refresher ours = [&refresher, scene](rex::ui::Presenter::GuestOutputRefreshContext& context) {
    if (!refresher(context)) return false;
    const auto from = std::chrono::steady_clock::now();
    Light(static_cast<rex::ui::d3d12::D3D12Presenter::D3D12GuestOutputRefreshContext&>(context).resource_uav_capable(), *scene);
    context.SetIs8bpc(false);
    g_cpu_ms = std::chrono::duration<float, std::milli>(std::chrono::steady_clock::now() - from).count();
    return true;
  };
  return g_refresh(self, mailbox, w, h, std::move(ours), is_8bpc);
}
void Install() {
  static bool tried = false;
  if (tried) return;
  static bool worker = false;
  if (!worker) worker = true, std::thread(Worker).detach();
  auto* graphics = rex::Runtime::instance() ? rex::Runtime::instance()->graphics_system() : nullptr;
  auto* presenter = graphics ? graphics->presenter() : nullptr;
  if (!presenter) return;
  tried = true;
  const HMODULE dll = GetModuleHandleW(L"rexruntime.dll");
  void* want = dll ? reinterpret_cast<void*>(GetProcAddress(dll, "?RefreshGuestOutputImpl@D3D12Presenter@d3d12@ui@rex@@MEAA_NIIIV?$function@$$A6A_NAEAVGuestOutputRefreshContext@Presenter@ui@rex@@@Z@std@@AEA_N@Z")) : nullptr;
  void** table = *reinterpret_cast<void***>(presenter);
  for (int i = 0; want && i < 40; ++i) {
    if (table[i] != want) continue;
    DWORD old = 0;
    if (!VirtualProtect(&table[i], sizeof(void*), PAGE_READWRITE, &old)) break;
    g_refresh = reinterpret_cast<RefreshFn>(want);
    table[i] = reinterpret_cast<void*>(&Refresh);
    VirtualProtect(&table[i], sizeof(void*), old, &old);
    Note("picture hook in place (entry %u)", i);
    if (HookRefreshAll()) {
      const uint32_t box = Mem()->SystemHeapAlloc(0x200, 0x20, rex::memory::kSystemHeapPhysical);
      if (box) { std::memset(Mem()->TranslateVirtual<uint8_t*>(box), 0, 0x200); g_box = box; g_clean_ready = true; }
    }
    Note("clean picture %s", g_clean_ready ? "on" : "not possible: menus get grass");
    return;
  }
  Note("picture hook not found; ray tracing off");
  g_failed = true;
}
}  // namespace

// 0x84BBDFF8, right after VdSwap: r30 + 4 = the 64 words it filled
void NptRtSwapWords(uint32_t at) {
  if (g_have_packet || !g_clean_ready || !GuestReadable(at + 4, 256)) return;
  uint32_t w[64];
  for (int i = 0; i < 64; ++i) w[i] = U(at + 4 + i * 4);
  int fetch = -1, show = -1;
  for (int i = 0; i < 58; ++i) { if (w[i] == 0x00054800u) fetch = i; if (w[i] == 0xC0036400u) show = i; }
  static bool told = false;
  if (!told) { told = true; std::string o; char b[16]; for (int i = 0; i < 20; ++i) { std::snprintf(b, sizeof b, " %08X", w[i]); o += b; } Note("show packet: fetch at %d, show at %d:%s", fetch, show, o.c_str()); }
  if (fetch < 0 || show < 0) return;
  std::memcpy(g_packet, w + fetch, 28);
  std::memcpy(g_packet + 7, w + show, 20);
  g_have_packet = true;
}
// 0x84683DD4: the game is about to draw a menu page or a board; everything before it has been sent to the graphics chip
int g_clean_turn = 0;
std::string g_stages;  // tests: what the main loop does in one picture, with the number of draws so far
void Stage(const char* what, uint32_t from) {
  if (std::string(REXCVAR_GET(npt_test_dir)).empty()) return;
  char b[48]; size_t n; { std::lock_guard lock(g_lock); n = g_draws.size(); }
  std::snprintf(b, sizeof b, " %s%X:%u", what, from, uint32_t(n));
  if (g_stages.size() < 900) g_stages += b;
}
void NptStage_846914EC() { Stage("", 0xEC); }
void NptStage_846914F0() { Stage("", 0xF0); }
void NptStage_84691500() { Stage("", 0x500); }
void NptStage_84691510() { Stage("", 0x510); }
void NptStage_84691518() { Stage("", 0x518); }
void NptStage_84691530() { Stage("", 0x530); }
// The first text, board or menu page after the field of a picture (846E64C0, 8472AD90, 846EF638, 84683DC0). This runs on the
// thread that only writes the picture's list of drawing steps; another thread works the list off and owns the graphics device.
// So one more step goes on the list, written as the game writes its own resolves (84B2A538): "call 84B287B8 with this block".
// The hook there knows our block and takes the picture. (Using the device from here directly hung the game after some frames.)
void NptHudStarts(int who) {
  if (!g_mode || !g_have_packet || !g_scene_ok || g_clean_turn || !REXCVAR_GET(npt_clean)) return;
  static const char* kWho[] = {"text", "board", "page", "clear"};
  { std::lock_guard lock(g_lock); if (g_draws.size() < 40) return; }
  const uint32_t box = g_box, e = 0x84EE7F10u;
  if (U(e + 17720) != 1) return;  // only while a picture is being written (84B1EA60 .. 84B1EB48)
  const uint32_t lists = U(e + 584), list = lists ? U(lists) : 0, bound = list ? U(list + 96) : 0;
  // only on the main picture: the stadium's big screen has texts and boards of its own
  if (!bound || U(bound + 40) != e + 18544) { Stage("other", bound ? U(bound + 40) - e : 0); return; }
  auto* ts = rex::runtime::ThreadState::Get();
  auto* run = rex::system::kernel_state()->function_dispatcher();
  if (!ts || !run) return;
  Stage(kWho[who & 3], 0);
  g_clean_turn = 1;
  auto* ctx = ts->context();
  const PPCContext saved = *ctx;
  uint64_t send[1] = {lists};
  run->ExecuteTrap(ts, 0x84B66E48, send, 1);  // what other lists of the picture hold joins this one first
  *ctx = saved;
  ctx->fpscr.restoreGuestBits(saved.fpscr.csr);
  if (U(list + 24) == U(list + 28)) return;    // nothing is being queued
  auto put = [](uint32_t at, uint32_t v) { rex::memory::store_and_swap<uint32_t>(Mem()->TranslateVirtual<uint8_t*>(at), v); };
  const uint32_t at = U(list + 16);
  put(at, 1089u << 16 | 8u); put(at + 4, 0x84B287B8u); put(at + 8, box + 0x40);
  put(list + 16, at + 12);
  ++g_clean_asked;
}
// 0x84B287B8, the game's resolve step, on the thread that owns the device: ours or one of the game's?
bool NptClean_84B287B8(PPCRegister& r3) {
  const uint32_t box = g_box, e = 0x84EE7F10u;
  static thread_local bool inside = false;
  if (!box || r3.u32 != box + 0x40 || inside) return false;
  const uint32_t dev = U(0x84EEC5A0u), size = U(e + 18192), r = box + 0x40;
  auto* ts = rex::runtime::ThreadState::Get();
  auto* run = rex::system::kernel_state()->function_dispatcher();
  if (!dev || !ts || !run || !GuestReadable(dev, 0x500)) return true;
  auto put = [](uint32_t at, uint32_t v) { rex::memory::store_and_swap<uint32_t>(Mem()->TranslateVirtual<uint8_t*>(at), v); };
  auto* ctx = ts->context();
  const PPCContext saved = *ctx;
  // the same resolve as at the end of the picture (84B1EFB8), without its clearing
  for (int i = 0; i < 20; ++i) put(r + i * 4, 0);
  put(r + 12, size >> 16); put(r + 16, size & 0xFFFF); put(r + 20, e + 18096); put(r + 64, 0x3F800000u);
  inside = true;
  uint64_t one[1] = {r};
  run->ExecuteTrap(ts, 0x84B287B8, one, 1);
  inside = false;
  uint64_t two[2] = {dev, 64};
  if (const uint32_t at = uint32_t(run->ExecuteTrap(ts, 0x84BC16E8, two, 2))) {
    uint32_t w[64], n = 0;
    w[n++] = 0xC0013D00u;  // write memory: the mark
    w[n++] = (Mem()->GetPhysicalAddress(box) & ~3u) | 2u;
    w[n++] = 1;
    for (int i = 0; i < 12; ++i) w[n++] = g_packet[i];
    w[n++] = 0x00054800u;  // texture 0 back to what the game had there
    for (int i = 0; i < 6; ++i) w[n++] = U(dev + 0x400 + i * 4);
    while (n < 64) w[n++] = 0x80000000u;
    for (uint32_t i = 0; i < 64; ++i) put(at + 4 + i * 4, w[i]);
    put(dev + 48, at + 256);
  }
  *ctx = saved;
  ctx->fpscr.restoreGuestBits(saved.fpscr.csr);
  return true;
}
void NptClean_84683DC0() { NptHudStarts(3); }
void NptClean_846EF638() { NptHudStarts(2); }

std::array<std::atomic<uint32_t>, 8> g_devices{};
std::atomic<int> g_from[10];
void NptRtDevice(uint32_t device) {
  if (g_device.exchange(device) == device) return;
  for (auto& d : g_devices) { uint32_t none = 0; if (d == device || d.compare_exchange_strong(none, device)) return; }
}
// The cameras of one picture. The stadium's big screen films the game with a camera of its own, and on some pictures that one
// came first: its light was then laid over the picture (Drew, 26 Dec 2026: "like it is trying to add a face on top of the
// face and the light flickers"). Every camera is counted now, and the one that draws the most is the picture's.
struct Cam { float m[16]; int n, last; };
std::vector<Cam> g_cams;
int g_cam_turn = 0;
bool TakeCamera(uint32_t at, int from) {  // g_lock held
  if (!GuestReadable(at, 64)) return false;
  float m[16];
  for (int i = 0; i < 16; ++i) m[i] = F(at + i * 4);
  // a real camera: the last row looks one way with length 1
  const float n = m[12] * m[12] + m[13] * m[13] + m[14] * m[14], x = m[0] * m[0] + m[1] * m[1] + m[2] * m[2], y = m[4] * m[4] + m[5] * m[5] + m[6] * m[6];
  if (!(std::fabs(n - 1.f) < .02f && std::fabs(m[15]) > 1.f && x > .5f && y > .5f)) return false;
  ++g_cam_turn;
  for (size_t k = g_cams.size(); k-- > 0;) if (!std::memcmp(g_cams[k].m, m, 64)) { ++g_cams[k].n; g_cams[k].last = g_cam_turn; return true; }
  if (g_cams.size() < 24) { Cam c; std::memcpy(c.m, m, 64); c.n = 1; c.last = g_cam_turn; g_cams.push_back(c); }
  ++g_from[from];
  return true;
}
void PickCamera() {  // g_lock held, once a picture
  g_have_vp = false;
  if (!g_cams.empty()) {
    size_t best = 0;
    for (size_t k = 1; k < g_cams.size(); ++k) if (g_cams[k].n > g_cams[best].n || (g_cams[k].n == g_cams[best].n && g_cams[k].last > g_cams[best].last)) best = k;
    std::memcpy(g_vp, g_cams[best].m, 64);
    g_have_vp = true;
    static int told = 0, seen = 0;
    if (g_cams.size() > 1 && (++seen % 200 == 1) && told++ < 60) {
      std::string w; char b[80];
      for (const Cam& c : g_cams) { std::snprintf(b, sizeof b, " [%d draws, last %d, wide %.2f high %.2f at %.0f]", c.n, c.last, std::sqrt(c.m[0] * c.m[0] + c.m[1] * c.m[1] + c.m[2] * c.m[2]), std::sqrt(c.m[4] * c.m[4] + c.m[5] * c.m[5] + c.m[6] * c.m[6]), c.m[15]); w += b; }
      Note("cameras %u, took %u:%s", uint32_t(g_cams.size()), uint32_t(best), w.c_str());
    }
  }
  g_cams.clear(); g_cam_turn = 0;
}
void NptRtConstants(uint32_t start, uint32_t data, uint32_t count) {
  if (!g_mode || start || count < 4) return;
  std::lock_guard lock(g_lock);
  TakeCamera(data, 8);
}
void NptRtNode(uint32_t) {}
// the game's own dark shapes under players: on a sunny day ours come from rays, so its drawing is told to draw nothing (and told back otherwise)
void OwnShadow(uint32_t model) {  // g_lock held
  static std::unordered_map<uint32_t, bool> mine;
  const auto known = mine.find(model);
  if (known == mine.end() ? U(model + 0x60) != 21 || U(model + 31 * 4) != 1 || Name(U(model)) != "player_shadow" : false) return;
  mine[model] = true;
  const bool rays = F(0x84E3C6C4u) > .08f && F(0x84E3C6D0u) > .5f && REXCVAR_GET(npt_rt_shadow) > 0.05 && !g_grass_only;
  rex::memory::store_and_swap<uint32_t>(Mem()->TranslateVirtual<uint8_t*>(model + 31 * 4), rays ? 0u : 1u);
}
void NptRtPalette(uint32_t palette, uint32_t model, uint32_t) {
  if (!g_mode) return;
  MarkIt(1, model);
  std::lock_guard lock(g_lock);
  if (model >= 0xA0000000u && model < 0xC0000000u && GuestReadable(model, 176)) OwnShadow(model);
  if (g_draws.size() < 2000) g_draws.push_back({palette, model});
  for (int i = 0; i < 8 && g_cams.empty(); ++i) if (const uint32_t d = g_devices[i]) TakeCamera(d + 0x700, i);
}

void NptTestNote(const std::string& text);  // npt_test.cpp
extern int g_npt_film;                       // npt_replay.cpp
extern uint32_t g_npt_picture;               // npt_towel.cpp
int g_blind = 0, g_no_ground = 0;
// tests: a picture that does not come for four seconds has every thread's calls written down (names: tools/hang.py)
std::atomic<uint64_t> g_last_picture{0};
void ChipState(const char* when) {
  const uint32_t d = U(0x84EEC5A0u), e = 0x84EE7F10u;
  if (!d) return;
  std::string o; char b[64];
  for (uint32_t k : {48u, 52u, 56u, 10760u, 10768u, 10772u, 10780u, 10784u, 10812u, 10872u, 13088u, 14752u, 14756u, 14764u, 14772u, 14780u, 14784u, 21464u, 21468u}) { std::snprintf(b, sizeof b, " %u=%X", k, U(d + k)); o += b; }
  for (uint32_t k : {10768u, 10772u}) { const uint32_t a = U(d + k); std::snprintf(b, sizeof b, " [%u]=%X,%X,%X", k, a ? U(a) : 0, a ? U(a + 4) : 0, a ? U(a + 8) : 0); o += b; }
  std::snprintf(b, sizeof b, " | main %u out %u of %u", U(e + 720), U(e + 756), U(e + 728)); o += b;
  Note("chip %s:%s", when, o.c_str());
}
void Watch() {
  std::vector<DWORD> done;
  for (bool told = false;; Sleep(500)) {
    const uint64_t last = g_last_picture;
    if (!last || GetTickCount64() - last < 4000) { told = false; continue; }
    if (told) continue;
    told = true;
    ChipState("hang");
    const uint64_t exe = reinterpret_cast<uint64_t>(GetModuleHandleW(nullptr));
    HANDLE all = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    THREADENTRY32 e{sizeof e};
    for (BOOL ok = Thread32First(all, &e); ok; ok = Thread32Next(all, &e)) {
      if (e.th32OwnerProcessID != GetCurrentProcessId() || e.th32ThreadID == GetCurrentThreadId()) continue;
      HANDLE t = OpenThread(THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION, FALSE, e.th32ThreadID);
      if (!t) continue;
      uint64_t pc[48]; int n = 0;
      if (SuspendThread(t) != DWORD(-1)) {
        CONTEXT c{}; c.ContextFlags = CONTEXT_FULL;
        if (GetThreadContext(t, &c)) while (n < 48 && c.Rip) {
          pc[n++] = c.Rip;
          DWORD64 base = 0; void* handler = nullptr; DWORD64 frame = 0;
          auto* f = RtlLookupFunctionEntry(c.Rip, &base, nullptr);
          if (f) RtlVirtualUnwind(UNW_FLAG_NHANDLER, base, c.Rip, f, &c, &handler, &frame, nullptr);
          else { MEMORY_BASIC_INFORMATION m{}; if (!VirtualQuery(reinterpret_cast<void*>(c.Rsp), &m, sizeof m) || m.State != MEM_COMMIT) break; c.Rip = *reinterpret_cast<uint64_t*>(c.Rsp); c.Rsp += 8; }
        }
        ResumeThread(t);
      }
      CloseHandle(t);
      std::string o; bool ours = false; char b[96];
      for (int i = 0; i < n; ++i) {
        HMODULE m = nullptr; char name[MAX_PATH] = "?";
        if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, reinterpret_cast<LPCSTR>(pc[i]), &m)) GetModuleFileNameA(m, name, MAX_PATH);
        const char* s = std::strrchr(name, '\\'); s = s ? s + 1 : name;
        if (uint64_t(m) == exe) std::snprintf(b, sizeof b, " EXE+%llX", pc[i] - exe), ours = true; else { std::snprintf(b, sizeof b, " %.10s+%llX", s, pc[i] - uint64_t(m)); ours |= !std::strncmp(s, "rexg", 4); }
        o += b;
      }
      if (ours) Note("hang thread %u:%s", uint32_t(e.th32ThreadID), o.c_str());
    }
    CloseHandle(all);
  }
}
void NptRtFrame() {
  if (!std::string(REXCVAR_GET(npt_test_dir)).empty()) { if (!g_last_picture) std::thread(Watch).detach(); g_last_picture = GetTickCount64(); }
  ++g_npt_picture;
  g_grass_only = REXCVAR_GET(npt_rt) <= 0 && REXCVAR_GET(npt_grass) > 0;
  g_mode = g_failed ? 0 : g_grass_only ? 1 : REXCVAR_GET(npt_rt);
  g_clean_turn = 0;
  { static int k = 0; if (++k % 400 == 0 && !g_stages.empty()) Note("stages:%s", g_stages.c_str()); g_stages.clear(); }
  if (!g_mode) return;
  Install();
  MarkIt(2, 0);
  static int swaps = 0;
  if (!std::string(REXCVAR_GET(npt_test_dir)).empty()) {
    if (++swaps % 1200 == 0 && swaps < 5000) g_marks.clear(), g_marking = 1;
    if (swaps % 1200 == 6 && g_marking) {
      g_marking = 0;
      uint32_t last = 0, n = 0, t0 = g_marks.empty() ? 0 : g_marks[0].us; std::string names;
      for (const Mark& m : g_marks) {
        const bool cut = m.what != 1 || m.us - last > 1500;
        if (cut && n) Note("   %u draws until %u:%s", n, last - t0, names.c_str()), n = 0, names.clear();
        if (m.what != 1) Note("%u thread %u what %u", m.us - t0, m.thread, m.what);
        else { if (!n) Note("%u thread %u draws", m.us - t0, m.thread); ++n; if (n < 6 || U(m.model + 0x60) != 52) { if (names.size() < 60) names += " " + Name(U(m.model)); } }
        last = m.us;
      }
      Note("   %u draws:%s", n, names.c_str());
    }
  }
  const auto from = std::chrono::steady_clock::now();
  static float g_build_ms = 0;
  static int twice = 0;
  std::vector<Draw> draws;
  auto job = std::make_shared<Job>();
  job->scene = std::make_shared<Scene>();
  Scene& s = *job->scene;
  {
    std::lock_guard lock(g_lock);
    draws.swap(g_draws);
    PickCamera();
    // A picture whose camera was not seen in time takes the last one: without it the light went out for that one picture (a flicker).
    static int blind = 0;
    if (g_have_vp) blind = 0; else if (++blind <= 3 && draws.size() > 3) { ++g_blind; g_have_vp = true; }
    s.ok = g_have_vp && draws.size() > 3;
    std::memcpy(s.vp, g_vp, 64);
    g_have_vp = false;
  }
  if (s.ok) {
    int people = 0, ground = 0;
    twice = 0;
    for (const Draw& d : draws) {
      if (d.model < 0xA0000000u || d.model >= 0xC0000000u || !GuestReadable(d.model, 176)) continue;
      const uint32_t check = Check(d.model);
      auto& shape = g_shapes[d.model];
      if (!shape || shape->check != check) shape = Read(d.model);
      if (!shape->use || !shape->bones || !GuestReadable(d.palette, shape->bones * 48)) continue;
      if (shape->skinned) {
        Job::One one{shape, std::vector<float>(shape->bones * 12), {}};
        if (!shape->old.empty()) {
          const uint32_t from = U(shape->record + 12), bytes = shape->points * shape->step;
          if (from >= 0x10000u && GuestReadable(from, bytes)) {
            one.fresh.resize(24 + bytes);
            for (int k = 0; k < 3; ++k) { const float c = F(shape->decl + 16 + k * 4), z = F(shape->decl + 32 + k * 4); std::memcpy(one.fresh.data() + k * 4, &c, 4); std::memcpy(one.fresh.data() + 12 + k * 4, &z, 4); }
            std::memcpy(one.fresh.data() + 24, B(from), bytes);
          }
        }
        for (size_t i = 0; i < one.m.size(); ++i) one.m[i] = F(d.palette + uint32_t(i) * 4);
        bool fine = true;
        // a head has bones nobody uses, with anything in them: such a bone takes the first one's place, the head stays
        for (size_t k = 0; k < one.m.size(); ++k) if (!(std::fabs(one.m[k]) < 100000.f)) {
          if (k < 12 || shape->bones != 61) { fine = false; break; }
          std::copy_n(one.m.begin(), 12, one.m.begin() + k / 12 * 12);
          k = k / 12 * 12 + 11;
        }
        // the same thing at the same place is drawn more than once (extra passes): one copy is enough
        for (size_t k = job->people.size(); fine && k-- > 0;) {
          const Job::One& o = job->people[k];
          if (o.shape->bones == one.shape->bones && o.shape->idx.size() == one.shape->idx.size() && std::fabs(o.m[3] - one.m[3]) + std::fabs(o.m[7] - one.m[7]) + std::fabs(o.m[11] - one.m[11]) < 3.f) { ++twice; fine = false; }
        }
        if (fine) job->people.push_back(std::move(one)), ++people;
      } else {
        Item item{shape, {}};
        for (int i = 0; i < 12; ++i) item.m[i] = F(d.palette + i * 4);
        ground += shape->kind == kGround;
        s.still.push_back(std::move(item));
      }
    }
    {  // nearest first: the limit then only ever drops people far away
      const float* v = s.vp;
      auto away = [v](const Job::One& o) { const float x = o.m[3], y = o.m[7], z = o.m[11]; return std::fabs(v[12] * x + v[13] * y + v[14] * z + v[15]) + 0.5f * std::fabs(v[0] * x + v[1] * y + v[2] * z + v[3]); };
      std::vector<std::pair<float, int>> order;
      for (size_t i = 0; i < job->people.size(); ++i) order.push_back({away(job->people[i]), int(i)});
      std::sort(order.begin(), order.end());
      std::vector<Job::One> sorted;
      for (auto& o : order) sorted.push_back(std::move(job->people[o.second]));
      job->people.swap(sorted);
    }
    if (g_shapes.size() > 6000) g_shapes.clear();
    static int told = 0;
    if (told < 6 && ++told) Note("draws %u people %d still %u ground %d", uint32_t(draws.size()), people, uint32_t(s.still.size()), ground);
    static int bare = 0;
    if (ground > 0) bare = 0; else if (bare++ == 0) ++g_no_ground;
    s.ok = ground > 0;  // a field: a match, a practice or a scene on the grass; menus stay as they are
    for (int k = 0; k < 3; ++k) s.sun[k] = F(0x84E3C6C0u + k * 4);
    const float n = std::sqrt(s.sun[0] * s.sun[0] + s.sun[1] * s.sun[1] + s.sun[2] * s.sun[2]);
    s.sun[3] = 0;
    s.lamp = std::fabs(n - 1.f) < .05f && s.sun[1] > .08f && F(0x84E3C6D0u) > .5f;  // the game's main light: the sun, or the lights of a hall or a night game
    if (s.lamp && SunPositionCovered() == 0 && std::fabs(s.sun[0]) > .05f) s.sun[3] = 1;
  }
  if (g_npt_film && s.ok && !std::string(REXCVAR_GET(npt_test_dir)).empty()) {  // tests: does every picture of a replay move?
    static int n = 0, camera = 0, people = 0; static float old_vp[16]; static std::vector<float> old;
    camera += std::memcmp(old_vp, s.vp, 64) != 0; std::memcpy(old_vp, s.vp, 64);
    std::vector<float> now; for (size_t i = 0; i < job->people.size() && i < 4; ++i) now.insert(now.end(), job->people[i].m.begin(), job->people[i].m.end());
    people += now != old; old.swap(now);
    if (++n == 60) { NptTestNote("replay: of 60 pictures the camera moved in " + std::to_string(camera) + ", the players in " + std::to_string(people)); n = camera = people = 0; }
  }
  {
    std::lock_guard lock(g_queue_lock);
    g_scenes.push_back(job->scene);
    while (g_scenes.size() > 6) g_scenes.pop_front();
    if (s.ok) g_jobs.push_back(job);
    while (g_jobs.size() > 6) g_jobs.pop_front();
  }
  g_scene_ok = s.ok;
  if (s.ok) g_queue_new.notify_one();
  g_build_ms = std::chrono::duration<float, std::milli>(std::chrono::steady_clock::now() - from).count();
  static int tick = 0, with = 0;
  with += s.ok;
  if (++tick % 300 == 0) {
    Note("frame %d mode %d scenes %d of 300, draws %u, gpu %.2f ms, cpu list %.2f ms, cpu game %.2f ms, people %d triangles, %d objects, sun %.2f %.2f %.2f on %.0f", tick, g_mode.load(), with, uint32_t(draws.size()), g_gpu_ms.load(), g_cpu_ms.load(), g_build_ms, g_seen_people.load(), g_seen_still.load(), s.sun[0], s.sun[1], s.sun[2], s.sun[3]);
    with = 0;
    Note("  clean pictures asked %d, got %d", g_clean_asked.exchange(0), g_clean_got.exchange(0));
    { std::string w; char b[24]; for (int k = 0; k < 40; ++k) { std::snprintf(b, sizeof b, " %.3g", F(0x84E3C6B0u + k * 4)); w += b; } Note("  sun record%s covered %d", w.c_str(), SunPositionCovered()); }
    std::string w; char b[64];
    for (int i = 0; i < 9; ++i) { std::snprintf(b, sizeof b, " %08X:%d", i < 8 ? g_devices[i].load() : 0u, g_from[i].load()); w += b; }
    size_t waiting; { std::lock_guard lock(g_queue_lock); waiting = g_scenes.size(); }
    Note("  camera from%s; drawn twice %d; camera borrowed %d, first pictures without a field %d, scenes waiting %u", w.c_str(), twice, g_blind, g_no_ground, uint32_t(waiting));
    static int lists = 0;
    if (s.ok && job->people.size() < 60 && lists++ < 6) for (const auto& o : job->people) Note("     %s bones %u tris %u at %.0f %.0f %.0f (%p)", o.shape->name.c_str(), o.shape->bones, uint32_t(o.shape->idx.size() / 3), o.m[3], o.m[7], o.m[11], o.shape.get());
  }
}
