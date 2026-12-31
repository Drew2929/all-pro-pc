// The hand towels move (Drew, 26 Dec 2026: "the towels are stuck to the players I want them to have they on animations like
// madden"). The towel piece (tools/equipment/towel.py) hangs on six places of its own: its draw has a bone list whose entries
// lie right behind the body's bones, so
//   84B10458 (sub_84B10438, which makes a model's list of bone matrices for one player and picture) gets room for six more,
//   84B104F8 (after 84B0E7F0 filled the list) writes them: a small piece of cloth worked out here, player by player.
// The cloth: five points below the belt, pulled by gravity, held back by the air, kept off the thighs, a little stiff.
// Matrices are 3 x 4 (rows), model at rest -> world, centimetres, y up. equipment\towel.txt has the places at rest.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>
#include <string>
#include <vector>

#include <rex/cvar.h>
#include <rex/filesystem.h>
#include <rex/memory/utils.h>
#include <rex/ppc.h>
#include <rex/system/kernel_state.h>

#include "guest_probe.h"

REXCVAR_DEFINE_BOOL(npt_towel_motion, true, "NPT", "Hand towels swing and flap (false: they hang still)");
void NptTestNote(const std::string& text);  // npt_test.cpp
uint32_t g_npt_picture = 0;                  // counted by npt_rt.cpp, once a picture

namespace {
struct V { float x = 0, y = 0, z = 0; };
V operator+(V a, V b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
V operator-(V a, V b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
V operator*(V a, float s) { return {a.x * s, a.y * s, a.z * s}; }
float Dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
V Cross(V a, V b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
float Len(V a) { return std::sqrt(Dot(a, a)); }
V Unit(V a, V other = {0, -1, 0}) { const float l = Len(a); return l > 1e-5f ? a * (1.f / l) : other; }
struct M { float m[12]; };
V Point(const M& a, V p) { return {a.m[0] * p.x + a.m[1] * p.y + a.m[2] * p.z + a.m[3], a.m[4] * p.x + a.m[5] * p.y + a.m[6] * p.z + a.m[7], a.m[8] * p.x + a.m[9] * p.y + a.m[10] * p.z + a.m[11]}; }
V Turn(const M& a, V p) { return {a.m[0] * p.x + a.m[1] * p.y + a.m[2] * p.z, a.m[4] * p.x + a.m[5] * p.y + a.m[6] * p.z, a.m[8] * p.x + a.m[9] * p.y + a.m[10] * p.z}; }

constexpr int kPlaces = 6;
constexpr float kStep = 3.f / (kPlaces - 1);  // the flap was tuned with four places
constexpr float kHalf = 5.6f;   // half the width
struct Cloth { V at, out; int bone[4]{}; float w[4]{}; };  // a point of the trousers under the towel, with its bones
struct Rest { bool ok = false; std::array<Cloth, kPlaces> cloth; std::array<V, kPlaces> at; V across{1, 0, 0}; int hip = 0, knee = 0, hip2 = 0, knee2 = 0; };
// The bones used: the pelvis is 0; the thigh under the towel and the other one, hip end and knee, by the model's bone count.
Rest g_rest[2][3];  // 0 the far body (52 bones), 1 the near one (92); at the front, on the hip, at the back
bool g_read = false;

struct State {
  uint32_t picture = 0; V hip; std::array<V, kPlaces> p, old; std::array<V, 4> leg{}; std::array<float, kPlaces> clear{}; double time = 0; float phase = 0; bool fresh = true;
  std::array<M, kPlaces> out[2]; uint32_t made[2] = {0, 0}; int place = -1; float pace = 0;
};
std::vector<State> g_states;
std::mutex g_lock;

auto* Mem() { return rex::system::kernel_memory(); }
uint32_t U(uint32_t p) { return rex::memory::load_and_swap<uint32_t>(Mem()->TranslateVirtual<const uint8_t*>(p)); }
float F(uint32_t p) { const uint32_t v = U(p); float f; std::memcpy(&f, &v, 4); return f; }
double Now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

void ReadRest() {
  g_read = true;
  std::ifstream in(rex::filesystem::GetExecutableFolder() / "equipment" / "towel.txt");
  int bones, place;
  while (in >> bones >> place) {
    Rest r;
    for (V& v : r.at) in >> v.x >> v.y >> v.z;
    in >> r.across.x >> r.across.y >> r.across.z;
    for (Cloth& c : r.cloth) { in >> c.at.x >> c.at.y >> c.at.z >> c.out.x >> c.out.y >> c.out.z; for (int k = 0; k < 4; ++k) { in >> c.bone[k] >> c.w[k]; if (c.bone[k] < 0 || c.bone[k] >= bones) c.bone[k] = 0, c.w[k] = 0; } }
    if (!in || place < 0 || place > 2) break;
    r.ok = true;
    if (bones == 52) g_rest[0][place] = r;
    if (bones == 92) g_rest[1][place] = r;
  }
}
// 0 / 1: a player's body with the towel piece, -1 anything else.
int Kind(uint32_t model) {
  if (!model || !GuestReadable(model, 176)) return -1;
  const uint32_t bones = U(model + 96), draws = U(model + 124);
  if (!(bones == 52 && draws == 130) && !(bones == 92 && draws == 134)) return -1;
  if (!g_read) ReadRest();
  const int k = bones == 92;
  return g_rest[k][0].ok && g_rest[k][1].ok && g_rest[k][2].ok ? k : -1;
}
V Joint(uint32_t model, int i) { const uint32_t a = U(model + 100) + uint32_t(i) * 48; return {F(a), F(a + 4), F(a + 8)}; }

V Off(V p, V a, V b, float radius) {  // out of a thigh
  const V ab = b - a; const float t = std::clamp(Dot(p - a, ab) / std::max(Dot(ab, ab), 1.f), 0.f, 1.f);
  const V c = a + ab * t, d = p - c; const float l = Len(d);
  return l < radius ? c + Unit(d, {0, 0, 1}) * radius : p;
}
float Away(V p, V a, V b) { const V ab = b - a; const float t = std::clamp(Dot(p - a, ab) / std::max(Dot(ab, ab), 1.f), 0.f, 1.f); return Len(p - (a + ab * t)); }
}  // namespace

// 0x84B10458 in sub_84B10438: r11 = the model's bone count, about to give the size; r30 = the model.
void NptTowelRoom_84B10458(PPCRegister& r11, PPCRegister& r30) {
  if (Kind(r30.u32) >= 0) r11.u64 = r11.u32 + kPlaces * 3;
}

namespace { void Piece(uint32_t model, uint32_t data, int kind, int place); }

// 0x84B104F8, after the matrices are made: r30 = the model, r31 = the list {type, count, 48, data}.
void NptTowel_84B104F8(PPCRegister& r30, PPCRegister& r31) {
  const uint32_t model = r30.u32, desc = r31.u32;
  if (!desc) return;
  const int kind = Kind(model);
  if (kind < 0) return;
  const uint32_t bones = U(model + 96), data = U(desc + 12);
  // Its bone list came with a pointer relative to itself; the game puts only its own lists right when it loads the model.
  for (uint32_t k = 0; k < 6; ++k) {
    const uint32_t draw = U(model + 128) + (kind ? 41u + k : 44u + k) * 48, list = GuestReadable(draw, 48) ? U(draw + 28) : 0;
    if (list && GuestReadable(list, 8) && U(list) == 0x80000000u + kPlaces && U(list + 4) == 5) rex::memory::store_and_swap<uint32_t>(Mem()->TranslateVirtual<uint8_t*>(list + 4), list + 8);
  }
  if (!GuestReadable(data, (bones + kPlaces * 3) * 48)) return;
  // Which of the three this player wears is only known when he is drawn, later: all three are worked out.
  const double begin = Now();
  for (int place = 0; place < 3; ++place) Piece(model, data, kind, place);
  static double spent = 0; static int calls = 0; static uint32_t first = 0;
  if (!calls++) first = g_npt_picture;
  spent += Now() - begin;
  if (calls == 20000) { char b[120]; std::snprintf(b, sizeof b, "towels: %.3f ms a picture (%d bodies in %u pictures)", spent * 1000. / std::max(1u, g_npt_picture - first), calls, g_npt_picture - first); NptTestNote(b); }
}

namespace {
void Piece(uint32_t model, uint32_t data, int kind, int place) {
  const uint32_t bones = U(model + 96);
  auto matrix = [&](int i) { M m; for (int k = 0; k < 12; ++k) m.m[k] = F(data + uint32_t(i) * 48 + k * 4); return m; };
  const Rest& rest = g_rest[kind][place];
  // hip end / knee of the thigh on the towel's side (x < 0 at rest), and of the other
  static const int kThigh[2][2][2] = {{{1, 3}, {5, 7}}, {{11, 16}, {1, 6}}};
  int near = 0;
  if (Joint(model, kThigh[kind][0][0]).x > 0) near = 1;
  const int *leg = kThigh[kind][near], *leg2 = kThigh[kind][near ^ 1];
  const M root = matrix(0);
  const V hip = Point(root, Joint(model, 0));
  auto store = [&](const std::array<M, kPlaces>& out) {
    for (int i = 0; i < kPlaces; ++i) for (int k = 0; k < 12; ++k)
      rex::memory::store_and_swap<float>(Mem()->TranslateVirtual<uint8_t*>(data + (bones + uint32_t(place * kPlaces + i)) * 48 + k * 4), out[size_t(i)].m[k]);
  };
  std::array<M, kPlaces> out;
  if (!REXCVAR_GET(npt_towel_motion) || !(std::fabs(hip.x) < 1e6f && std::fabs(hip.y) < 1e6f && std::fabs(hip.z) < 1e6f)) { out.fill(root); store(out); return; }

  std::lock_guard lock(g_lock);
  // Which player: the one whose hips were nearest to these a moment ago.
  State* s = nullptr; float best = 90.f;
  for (State& t : g_states) {
    if (g_npt_picture - t.picture > 6 || t.place != place) continue;
    const float d = Len(t.hip - hip);
    if (d < (t.picture == g_npt_picture ? 3.f : best)) { best = t.picture == g_npt_picture ? 0.f : d; s = &t; }
  }
  if (!s) {
    for (State& t : g_states) if (g_npt_picture - t.picture > 60) { s = &t; break; }
    if (!s) { if (g_states.size() > 900) g_states.clear(); g_states.emplace_back(); s = &g_states.back(); }
    *s = State{}; s->place = place; s->phase = hip.x * .013f + hip.z * .017f;
  }
  if (!s->fresh && s->picture == g_npt_picture && s->made[kind] == g_npt_picture) { store(s->out[kind]); return; }
  const double now = Now();
  const bool step = s->fresh || s->picture != g_npt_picture;
  const float size = std::clamp(Len(V{root.m[1], root.m[5], root.m[9]}), .5f, 2.f);
  std::array<V, kPlaces> still;
  // The trousers move with waist, hips and thighs together: the towel is pinned to their cloth, not to the pelvis alone (Drew,
  // 26 Dec 2026: "out the body with no holder ... make it look like it tucked in the pants").
  std::array<V, kPlaces> skin, out_of;
  for (int i = 0; i < kPlaces; ++i) {
    const Cloth& c = rest.cloth[size_t(i)]; V p, n; float w = 0;
    for (int k = 0; k < 4; ++k) if (c.w[k] > 0) { const M m = matrix(c.bone[k]); p = p + Point(m, c.at) * c.w[k]; n = n + Turn(m, c.out) * c.w[k]; w += c.w[k]; }
    if (w < .5f || !(std::fabs(p.x) < 1e6f)) p = Point(root, c.at), n = Turn(root, c.out);
    skin[size_t(i)] = p; out_of[size_t(i)] = Unit(n, {0, 0, 1});
    still[size_t(i)] = p + out_of[size_t(i)] * (Dot(rest.at[size_t(i)] - c.at, c.out) * size);
  }
  // not into the trousers: kept outside the planes of the cloth around its height
  auto lie = [&](V p, int i, float room) {
    for (int k = std::max(0, i - 1); k <= std::min(kPlaces - 1, i + 1); ++k) {
      const V d = p - skin[size_t(k)]; const float off = Dot(d, out_of[size_t(k)]);
      const float near_ = std::clamp(1.f - (std::fabs(d.y) - 3.f * size) / (4.f * size), 0.f, 1.f);
      if (off < room * near_ && near_ > 0 && off > -14.f * size) p = p + out_of[size_t(k)] * ((room - off) * near_);
    }
    return p;
  };
  if (step) {
    float dt = s->fresh ? 1.f / 60.f : float(std::clamp(now - s->time, 1. / 240., 1. / 20.));
    const V a1 = Point(matrix(leg[0]), Joint(model, leg[0])), b1 = Point(matrix(leg[1]), Joint(model, leg[1]));
    const V a2 = Point(matrix(leg2[0]), Joint(model, leg2[0])), b2 = Point(matrix(leg2[1]), Joint(model, leg2[1]));
    const V ra = Joint(model, leg[0]), rb = Joint(model, leg[1]);
    if (s->fresh || Len(still[0] - s->p[0]) > 140.f) { s->p = still; s->old = still; s->fresh = false; }
    s->leg = {a1, b1, a2, b2};
    const V from = s->p[0], to = still[0];
    const int n = 5; const float h = dt / n;
    std::array<float, kPlaces> long_{}; auto& clear = s->clear;
    for (int i = 1; i < kPlaces; ++i) long_[size_t(i)] = Len(rest.at[size_t(i)] - rest.at[size_t(i - 1)]) * size, clear[size_t(i)] = std::max(6.f, Away(rest.cloth[size_t(i)].at, ra, rb) - .6f) * size;  // the leg's bones only keep it out of the far side: the cloth's own points do the fine work
    const V side = Unit(Turn(root, rest.across), {1, 0, 0});
    const V run = (to - from) * (1.f / dt); s->pace += (Len(run) - s->pace) * std::min(1.f, dt * 5.f);
    for (int q = 1; q <= n; ++q) {
      const V was = s->p[0];
      s->p[0] = from + (to - from) * (float(q) / n); s->old[0] = was;
      s->phase += h * (5.f + std::min(s->pace, 900.f) * .009f);
      for (int i = 1; i < kPlaces; ++i) {
        V& p = s->p[size_t(i)]; V& o = s->old[size_t(i)];
        const V v = (p - o) * (1.f / h);
        const float flap = std::max(0.f, std::min(s->pace, 900.f) - 260.f) * .16f * float(i) / float(kPlaces - 1);
        V a = V{0, -981.f, 0} - v * 3.6f + side * (flap * std::sin(s->phase * 1.7f - i * 1.25f * kStep)) + Unit(Cross(side, {0, 1, 0}), {0, 0, 1}) * (flap * .8f * std::sin(s->phase * 2.3f - i * 1.6f * kStep));
        const V next = p + v * h + a * (h * h);
        o = p; p = next;
      }
      for (int round = 0; round < 7; ++round) {
        for (int i = 1; i < kPlaces; ++i) {  // its length, and a little stiff
          V& p = s->p[size_t(i)];
          const V up = i > 1 ? Unit(s->p[size_t(i - 1)] - s->p[size_t(i - 2)]) : Unit(still[1] - still[0]);
          const V want = s->p[size_t(i - 1)] + up * long_[size_t(i)];
          p = p + (want - p) * (i == 1 ? .30f : .085f);
          p = Off(p, a1, b1, clear[size_t(i)]);
          p = Off(p, a2, b2, 11.f * size);
          p = lie(p, i, .55f * size);
          if (p.y < 1.5f) p.y = 1.5f;
          p = s->p[size_t(i - 1)] + Unit(p - s->p[size_t(i - 1)]) * long_[size_t(i)];
        }
      }
      for (int i = 1; i < kPlaces; ++i) s->p[size_t(i)] = lie(Off(Off(s->p[size_t(i)], a2, b2, 11.f * size), a1, b1, clear[size_t(i)]), i, .55f * size);  // the legs have the last word
      for (int i = 1; i < kPlaces; ++i) {  // no speed the cloth cannot have
        const V d = s->p[size_t(i)] - s->old[size_t(i)]; const float l = Len(d), most = 1100.f * h;
        if (l > most) s->old[size_t(i)] = s->p[size_t(i)] - d * (most / l);
      }
    }
    s->time = now;
  }
  // Each place: moved to its point, turned from how the towel hangs at rest to how it hangs now.
  for (int i = 0; i < kPlaces; ++i) {
    auto dir = [&](const std::array<V, kPlaces>& p) {
      const V a = i > 0 ? Unit(p[size_t(i)] - p[size_t(i - 1)]) : V{}, b = i < kPlaces - 1 ? Unit(p[size_t(i + 1)] - p[size_t(i)]) : V{};
      return Unit(a + b);
    };
    V d0 = dir(rest.at), d1 = dir(s->p);
    if (i == 0) d1 = Unit(Unit(still[1] - still[0]) + d1);
    const V w0 = Unit(rest.across - d0 * Dot(rest.across, d0)), n0 = Cross(w0, d0);
    V wx = Unit(Turn(root, rest.across), {1, 0, 0}); wx = Unit(wx - d1 * Dot(wx, d1), {1, 0, 0});
    V nx = Cross(wx, d1);
    // Close to a thigh it lies on it: its face turns to where the leg is not, and there is no room to twist.
    float free_ = 1.f;
    for (int leg = 0; leg < 2 && i > 0; ++leg) {
      const V a = s->leg[size_t(leg * 2)], ab = s->leg[size_t(leg * 2 + 1)] - a; const V p = s->p[size_t(i)];
      const V away = p - (a + ab * std::clamp(Dot(p - a, ab) / std::max(Dot(ab, ab), 1.f), 0.f, 1.f));
      const float far_ = Len(away), radius = leg ? 11.f * size : s->clear[size_t(i)];
      const float close = std::clamp(1.f - (far_ - radius) / (6.f * size), 0.f, 1.f); free_ = std::min(free_, 1.f - close);
      V out_ = away - d1 * Dot(away, d1);
      if (close <= 0.f || Len(out_) < .3f * far_) continue;
      out_ = Unit(out_); const float face = Dot(out_, nx) < 0 ? -1.f : 1.f;  // the back may lie on the leg as well as the front
      nx = Unit(nx * (1.f - close) + out_ * (face * close), nx); wx = Unit(Cross(d1, nx), wx);
    }
    const float twist = std::clamp((s->pace - 200.f) / 700.f, 0.f, 1.f) * .06f * kStep * i * std::sin(s->phase * .9f - i * .8f * kStep) * (.25f + .75f * free_);
    V w1 = wx * std::cos(twist) + nx * std::sin(twist);
    V n1 = Cross(w1, d1);
    const V c[3] = {w0, d0, n0}, e[3] = {w1, d1, n1};
    M m; float r[3][3] = {};
    for (int k = 0; k < 3; ++k) {
      const float ev[3] = {e[k].x, e[k].y, e[k].z}, cv[3] = {c[k].x, c[k].y, c[k].z};
      for (int y = 0; y < 3; ++y) for (int x = 0; x < 3; ++x) r[y][x] += ev[y] * cv[x] * size;
    }
    V p = s->p[size_t(i)];
    for (int leg = 0; leg < 2 && i > 0; ++leg) for (float edge : {-1.f, 1.f}) {  // its edges stay out of the legs too
      const V e = p + w1 * (edge * kHalf * size), moved = Off(e, s->leg[size_t(leg * 2)], s->leg[size_t(leg * 2 + 1)], (leg ? 11.f * size : s->clear[size_t(i)]) - .6f * size);
      p = p + (moved - e);
    }
    const V q = rest.at[size_t(i)]; const float pv[3] = {p.x, p.y, p.z};
    for (int y = 0; y < 3; ++y) { for (int x = 0; x < 3; ++x) m.m[y * 4 + x] = r[y][x]; m.m[y * 4 + 3] = pv[y] - (r[y][0] * q.x + r[y][1] * q.y + r[y][2] * q.z); }
    out[size_t(i)] = m;
  }
  s->hip = hip; s->picture = g_npt_picture; s->out[kind] = out; s->made[kind] = g_npt_picture;
  store(out);
  static int told = 0;
  if (told < 60 && ++told % 5 == 0) {
    char b[160]; std::snprintf(b, sizeof b, "towel kind %d place %d size %.2f hip %.0f %.0f %.0f end %.0f %.0f %.0f states %zu", kind, place, size, hip.x, hip.y, hip.z, s->p.back().x, s->p.back().y, s->p.back().z, g_states.size());
    NptTestNote(b);
  }
}
}  // namespace
