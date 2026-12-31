// NFL Prime Time: real ray tracing on the game's own 3D scene (inline rays, shader model 6.5)
#define RS "RootConstants(num32BitConstants=4, b1), CBV(b0), SRV(t0), SRV(t1), SRV(t2), SRV(t3), SRV(t4), SRV(t5), DescriptorTable(SRV(t6, numDescriptors=6), UAV(u0, numDescriptors=6)), StaticSampler(s0, filter=FILTER_MIN_MAG_MIP_LINEAR, addressU=TEXTURE_ADDRESS_CLAMP, addressV=TEXTURE_ADDRESS_CLAMP), StaticSampler(s1, filter=FILTER_MIN_MAG_MIP_LINEAR, addressU=TEXTURE_ADDRESS_WRAP, addressV=TEXTURE_ADDRESS_WRAP)"
RaytracingAccelerationStructure Scene : register(t0);
ByteAddressBuffer Vs : register(t1); ByteAddressBuffer Is : register(t2); ByteAddressBuffer Vd : register(t3); ByteAddressBuffer Id : register(t4);
struct Inst { uint ib, vb, flags; float gloss; float3 color; float pad; float4 m0, m1, m2; };
StructuredBuffer<Inst> Insts : register(t5);
Texture2D<float4> Color : register(t6); Texture2D<float4> A : register(t7); Texture2D<float4> Guide : register(t8); Texture2D<float4> Hist : register(t9); Texture2D<float4> OldGuide : register(t10); Texture2D<float4> Refl : register(t11);
RWTexture2D<float4> Out0 : register(u0); RWTexture2D<float4> Out1 : register(u1); RWTexture2D<float4> Out2 : register(u2); RWTexture2D<float4> OutFull : register(u3);
SamplerState lin : register(s0); SamplerState tile : register(s1);
cbuffer C : register(b0) { float4 vp[4]; float4 inv[4]; float4 old_vp[4]; float4 eye, sun, power, more; uint2 full, low; uint frame, rays, bounces, flags; } // power: x light, y sun shadow, z mirror, w bounce; flags 1 history ok, 2 sun, 4 view, 8 rain, 16 snow, 32 standing grass, 64 grass only (no light passes)
cbuffer P : register(b1) { uint step_, p1, p2, p3; }
float3 pic(float2 uv) { return p2 ? OldGuide.SampleLevel(lin, uv, 0).rgb : Color.SampleLevel(lin, uv, 0).rgb; } // p2: OldGuide holds the picture before the menus went on it
float4 mulv(float4 m[4], float4 v) { return float4(dot(m[0], v), dot(m[1], v), dot(m[2], v), dot(m[3], v)); }
float3 to_lin(float3 c) { return pow(saturate(c), 2.2); } float3 to_out(float3 c) { return pow(saturate(c), 1.0 / 2.2); }
float luma(float3 c) { return dot(c, float3(.2126, .7152, .0722)); }
uint hash(uint x) { x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16; return x; }
static uint seed; float rnd() { seed = hash(seed + 0x9e3779b9u); return float(seed >> 8) * (1.0 / 16777216.0); }
float3 view_dir(float2 uv) { float4 n = float4(uv.x * 2 - 1, 1 - uv.y * 2, 1, 1); float4 p = mulv(inv, n); return normalize(p.xyz / p.w - eye.xyz); }
struct Hit { float t; float3 p, n, color; float gloss; uint kind; uint id; };
static const uint GROUND = 1, PEOPLE = 2, HELMET = 4, FACE = 8;
float3 vtx(bool dyn, uint i) { return dyn ? asfloat(Vd.Load3(i * 16)) : asfloat(Vs.Load3(i * 12)); }
float3 unpack_n(uint w) { return normalize(float3(int(w << 24) >> 24, int(w << 16) >> 24, int(w << 8) >> 24)); }
Hit trace(float3 o, float3 d, float a, float b, uint mask) {
    RayDesc r; r.Origin = o; r.Direction = d; r.TMin = a; r.TMax = b; RayQuery<RAY_FLAG_FORCE_OPAQUE> q; q.TraceRayInline(Scene, 0, mask, r); q.Proceed(); Hit h = (Hit)0; h.t = -1;
    if (q.CommittedStatus() != COMMITTED_TRIANGLE_HIT) return h;
    h.t = q.CommittedRayT(); h.p = o + d * h.t; h.id = q.CommittedInstanceID(); uint t = q.CommittedPrimitiveIndex(); Inst s = Insts[h.id]; bool dyn = (s.flags & 256) != 0; uint3 i = dyn ? Id.Load3(t * 12) : Is.Load3((s.ib + t * 3) * 4) + s.vb;
    if (dyn) { float2 bc = q.CommittedTriangleBarycentrics(); uint w0 = Vd.Load(i.x * 16 + 12), w1 = Vd.Load(i.y * 16 + 12), w2 = Vd.Load(i.z * 16 + 12); h.n = normalize(unpack_n(w0) * (1 - bc.x - bc.y) + unpack_n(w1) * bc.x + unpack_n(w2) * bc.y); uint m = w0 >> 24; h.kind = PEOPLE | ((m & 1) ? HELMET : 0) | ((m & 2) ? FACE : 0); h.color = (m & 1) ? .22 : .32; h.gloss = (m & 1) ? 1 : 0;
        float3 g = normalize(cross(vtx(true, i.y) - vtx(true, i.x), vtx(true, i.z) - vtx(true, i.x))); if (dot(g, d) > 0) g = -g; if (dot(h.n, g) < 0) h.n = -h.n; if (dot(h.n, d) > 0) h.n = normalize(h.n - d * dot(h.n, d) * 1.05); }
    else { float3 x = vtx(false, i.x), y = vtx(false, i.y), z = vtx(false, i.z); float3 g = cross(y - x, z - x); g = float3(dot(s.m0.xyz, g), dot(s.m1.xyz, g), dot(s.m2.xyz, g)); h.n = g / max(length(g), 1e-9); if (dot(h.n, d) > 0) h.n = -h.n; h.kind = s.flags & 255; h.color = s.color; h.gloss = s.gloss; }
    return h; }
bool blocked(float3 o, float3 d, float a, float b, uint mask) { RayDesc r; r.Origin = o; r.Direction = d; r.TMin = a; r.TMax = b; RayQuery<RAY_FLAG_ACCEPT_FIRST_HIT_AND_END_SEARCH | RAY_FLAG_FORCE_OPAQUE> q; q.TraceRayInline(Scene, 0, mask, r); q.Proceed(); return q.CommittedStatus() == COMMITTED_TRIANGLE_HIT; }
float3 sky(float3 d) { float day = sun.w; float3 up = lerp(float3(.55, .57, .62), float3(.72, .92, 1.25), day), side = lerp(float3(.38, .38, .40), float3(.95, .98, 1.02), day); return lerp(side, up, saturate(d.y * 1.4)); }
float3 around(float3 n, float3 a) { float s = n.z >= 0 ? 1.0 : -1.0, c = -1.0 / (s + n.z), b = n.x * n.y * c; float3 t = float3(1 + s * n.x * n.x * c, s * b, -s * n.x), u = float3(b, s + n.y * n.y * c, -n.y); return t * a.x + u * a.y + n * a.z; }
float3 cosine(float3 n) { float a = 6.2831853 * rnd(), q = rnd(), s = sqrt(q); return around(n, float3(cos(a) * s, sin(a) * s, sqrt(1 - q))); }
float3 sun_dir() { float a = 6.2831853 * rnd(), r = sqrt(rnd()) * lerp(.085, .010, sun.w); return normalize(around(sun.xyz, float3(cos(a) * r, sin(a) * r, 1))); }
// the light leaving a place a ray hit: from this very picture when the picture shows that place, else worked out from its material
float3 leaving(Hit h) {
    float4 c = mulv(vp, float4(h.p, 1)); if (c.w > 20) { float2 uv = float2(c.x / c.w * .5 + .5, .5 - c.y / c.w * .5); if (all(uv > .004) && all(uv < .996)) { float3 to = h.p - eye.xyz; float l = length(to); if (!blocked(eye.xyz, to / l, 5, l - 3 - l * .002, 0xff)) return to_lin(pic(uv)); } }
    float s = (flags & 2) ? saturate(dot(h.n, sun.xyz)) : 0; if (s > 0 && blocked(h.p + h.n * 1.5, sun.xyz, .5, 20000, 0xff)) s = 0; return h.color * (.42 * sky(h.n) * (.6 + .4 * h.n.y) + s * float3(1.0, .95, .86) * .9); }

float cell(float2 p) { int2 i = int2(floor(p)); float2 f = p - i; f = f * f * (3 - 2 * f); float4 v; [unroll] for (int k = 0; k < 4; ++k) v[k] = float(hash(uint(i.x + (k & 1) + 5000) + uint(i.y + (k >> 1) + 5000) * 65537u) & 1023) / 1023; return lerp(lerp(v.x, v.y, f.x), lerp(v.z, v.w, f.x), f.y); }
float wet(float3 p) { float n = cell(p.xz / 260) * .5 + cell(p.xz / 95 + 7) * .32 + cell(p.xz / 31 + 3) * .18; return .08 + .72 * smoothstep(.49, .70, n); } // rain: water stands in patches
[RootSignature(RS)] [numthreads(8, 8, 1)] void trace_main(uint3 id : SV_DispatchThreadID) {
    uint2 p = id.xy; if (any(p >= low)) return; seed = hash(p.x + p.y * 8192u + frame * 0x1f123bb5u); float2 uv = (float2(p) + .5) / float2(low); float3 d = view_dir(uv);
    Hit h = trace(eye.xyz, d, 5, 60000, 0xff); if (h.t < 0) { Out0[p] = float4(1, 1, 1, 1); Out1[p] = 0; Out2[p] = float4(0, 0, 0, -1); return; }
    if ((flags & 8) && (h.kind & GROUND)) h.gloss = wet(h.p) * (1 - smoothstep(5000, 9000, h.t)); bool body = (h.kind & PEOPLE) != 0; float3 o = h.p + h.n * ((body ? 1.1 : .35) + h.t * .0004); bool face = (h.kind & FACE) != 0; float near = face ? 14 : body ? 1.2 : .05; uint count = rays * (body ? 2 : 1);  // a face does not shade itself: nose and brow are the game's own work
    float3 sum = 0; float here = 1e-3; 
    for (uint r = 0; r < count; ++r) { float3 q = o, dir = cosine(h.n), carry = 1, got = 0;
        [loop] for (uint k = 0; k < bounces; ++k) { Hit b = trace(q, dir, k ? .3 : near, k ? 6000 : 3000, 0xff); if (b.t < 0) { got += carry * sky(dir); break; } float3 e = leaving(b) * power.w; got += carry * e; carry *= saturate(b.color * 1.2); if (k + 1 >= bounces) break; q = b.p + b.n * .5; dir = cosine(b.n); }
        sum += got; }
    sum /= max(count, 1u); float shade = 1; if ((flags & 2) && dot(h.n, sun.xyz) > 0) { float3 sd = sun_dir(); float3 so = h.p + h.n * ((h.kind & PEOPLE) ? 1.6 : .4) + sd * .5; if (blocked(so, sd, face ? 30 : (h.kind & PEOPLE) ? 2.5 : .3, 1500, 2)) shade = 0; }
    // what an open place facing the same way would get: the game's own flat light
    float3 open = lerp(float3(.16, .18, .13), sky(normalize(h.n + float3(0, .35, 0))), saturate(.5 + .5 * h.n.y)); float3 ratio = sum / max(lerp(luma(open).xxx, open, .85), .05);
    Out0[p] = float4(min(ratio, 3), shade); Out2[p] = float4(h.n * .5 + .5, h.t * ((h.kind & HELMET) ? 1 : 1)); float4 m = 0;
    if (h.gloss > 0 && power.z > 0) { float3 rd = reflect(d, h.n); rd = normalize(rd + (float3(rnd(), rnd(), rnd()) - .5) * ((h.kind & GROUND) ? 0. : .05)); Hit b = trace(o, rd, 1.5, 30000, 0xff); float f = .045 + .955 * pow(1 - saturate(dot(-d, h.n)), 5); float3 c = b.t < 0 ? sky(rd) * 1.1 : leaving(b); if (h.kind & GROUND) { if (!(b.t >= 0 && (b.kind & PEOPLE))) c = luma(sky(rd)).xxx * float3(.40, .42, .46); f = min(f * 1.6, .45); } m = float4(c, f * h.gloss); }
    Out1[p] = m; }

[RootSignature(RS)] [numthreads(8, 8, 1)] void time_main(uint3 id : SV_DispatchThreadID) { // A = new, Hist = old result (a = shadow), Refl = old lengths
    int2 p = id.xy; if (any(uint2(p) >= low)) return; float4 g = Guide[p], n = A[p]; if (g.w < 0) { Out0[p] = n; Out1[p] = 0; return; }
    float4 lo = 1e9, hi = -1e9, mean = 0, sq = 0; [unroll] for (int y = -1; y <= 1; ++y) [unroll] for (int x = -1; x <= 1; ++x) { float4 s = A[clamp(p + int2(x, y), 0, int2(low) - 1)]; mean += s; sq += s * s; } mean /= 9; float4 dev = sqrt(max(sq / 9 - mean * mean, 0)); lo = mean - dev * 2.2 - .05; hi = mean + dev * 2.2 + .05;
    float2 uv = (float2(p) + .5) / float2(low); float3 w = eye.xyz + view_dir(uv) * g.w; float4 c = mulv(old_vp, float4(w, 1)); float len = 0; float4 h = n; if ((flags & 1) && c.w > 1) { float2 ou = float2(c.x / c.w * .5 + .5, .5 - c.y / c.w * .5); if (all(ou > 0) && all(ou < 1)) { int2 op = int2(ou * float2(low)); float4 og = OldGuide[op]; float was = og.w, want = length(w - more.xyz); if (was > 0 && abs(was - want) < 4 + want * .012 && dot(og.xyz * 2 - 1, g.xyz * 2 - 1) > .7) { h = Hist.SampleLevel(lin, ou, 0); len = Refl[op].x * 255; } } }
    len = min(len + 1, 24); h = clamp(h, lo, hi); Out0[p] = lerp(h, n, 1 / len); Out1[p] = float4(len / 255, 0, 0, 0); }

[RootSignature(RS)] [numthreads(8, 8, 1)] void soft_main(uint3 id : SV_DispatchThreadID) { // edge-stopping blur, step_ wide
    int2 p = id.xy; if (any(uint2(p) >= low)) return; float4 g = Guide[p], c = A[p]; if (g.w < 0) { Out0[p] = c; return; } float3 n = g.xyz * 2 - 1; float4 sum = c * .25; float2 tot = .25; static const float k[3] = {.375, .25, .0625}; float lc = luma(c.rgb), sure = saturate(Refl[p].x * 255 / 10); float kl = lerp(.25, 2.2, sure), ks = lerp(.2, .9, sure);
    [loop] for (int y = -2; y <= 2; ++y) [loop] for (int x = -2; x <= 2; ++x) { if (!x && !y) continue; int2 q = p + int2(x, y) * int(step_); if (any(q < 0) || any(q >= int2(low))) continue; float4 s = Guide[q]; if (s.w < 0) continue; float w = k[abs(x)] * k[abs(y)] * pow(saturate(dot(s.xyz * 2 - 1, n)), 24) * exp(-abs(s.w - g.w) / (1.5 + g.w * .01 * step_)); float4 v = A[q]; float wl = w * exp(-abs(luma(v.rgb) - lc) * kl), ws = w * exp(-abs(v.a - c.a) * ks) * (step_ > 2 ? .25 : 1); sum.rgb += v.rgb * wl; sum.a += v.a * ws; tot += float2(wl, ws); }
    Out0[p] = float4(sum.rgb / tot.x, sum.a / tot.y); }

// ---- standing grass: blades 3 cm tall, looked for along the view ray (Drew, 26 Dec 2026: "the grass still looks like a flat surface").
// Each blade takes the color the game painted at its root, so lines, numbers and logos are made of blades too.
static const float TALL = 2.6;
struct Blade { float2 root; float shade, up; bool hit; };
Blade blade(float2 g, float3 d, float s, float jit, float stop, float2 lean) { // g: where the ray meets the ground, s: distance between blades, stop: height at which something else is in the way
    float dy = max(-d.y, .02); float2 k = d.xz / dy; float run = TALL * length(k); int n = clamp((int)ceil(run / (.50 * s)), 5, 18); float st = TALL / n;
    Blade b; b.root = g; b.shade = .26; b.up = 0; b.hit = false; float y = TALL - st * jit;
    [loop] for (int i = 0; i < n && y > stop; ++i, y -= st) {
        float2 q = g - (k + lean) * y; int2 c = int2(floor(q / s)); uint r = hash(uint(c.x + 40000) + uint(c.y + 40000) * 65537u);
        float h = TALL * (.50 + .50 * float(r & 255) / 255); if (y > h) continue; float3 v = float3((r >> 8) & 255, (r >> 16) & 255, r >> 24) / 255 - .5; float u = y / h; float2 root = (float2(c) + .5 + v.xy * .55) * s, e = q - root - float2(v.z, v.x) * 1.25 * s * u; float w = .31 * s * (1 - .80 * u);
        if (dot(e, e) > w * w) continue; b.root = root; b.up = y / TALL; b.shade = (.30 + 1.10 * b.up) * (.72 + .56 * float((r >> 12) & 255) / 255); b.hit = true; return b; }
    return b; }
bool painted(float3 q, float3 own, out float3 c) { // the picture's color at a place on the ground, when the picture shows it
    c = 0; float4 v = mulv(vp, float4(q, 1)); if (v.w < 5) return false; float2 uv = float2(v.x / v.w * .5 + .5, .5 - v.y / v.w * .5); if (any(uv < .001) || any(uv > .999)) return false;
    c = to_lin(pic(uv)); float3 dif = abs(c - own); if (max(dif.r, max(dif.g, dif.b)) < .035 + .35 * luma(own)) return true;
    float3 to = q - eye.xyz; float l = length(to); return !blocked(eye.xyz, to / l, 5, l - 1.5 - l * .0005, 2); }
bool green(float3 c) { return c.g > max(c.r, c.b) * 1.05; }
bool beside(uint2 p, float far) { // is a player within a few dots?
    static const float2 o[12] = {float2(1, 0), float2(.7, .7), float2(0, 1), float2(-.7, .7), float2(-1, 0), float2(-.7, -.7), float2(0, -1), float2(.7, -.7), float2(2.4, 0), float2(0, 2.4), float2(-2.4, 0), float2(0, -2.4)};
    [loop] for (int i = 0; i < 12; ++i) { float3 e = view_dir((float2(p) + .5 + o[i] * 3.5 * float(full.y) / 1440) / float2(full)); if (blocked(eye.xyz, e, 5, far, 2)) return true; } return false; }
bool hair(uint2 p, float px, float far, float3 c) { // hair and dreads are not in the scene: is a head so close that this dot may be its hair? far: how far the ground is
    static const float rings[6] = {10, 26, 52, 95, 160, 250}; float reach = max(c.r, max(c.g, c.b)) < .16 ? 38 : 17, dot_ = length(view_dir((float2(p) + float2(1.5, .5)) / float2(full)) - view_dir((float2(p) + .5) / float2(full))), scale = float(full.y) / 1440;
    [loop] for (int k = 0; k < (px < .45 ? 6 : px < .8 ? 3 : 1); ++k) [loop] for (int i = 0; i < 8; ++i) { float a = (i + (k & 1) * .5) * .7853982, r = rings[k] * scale; float2 q = float2(p) + .5 + float2(cos(a), sin(a)) * r; if (any(q < 0) || any(q >= float2(full))) continue;
        Hit b = trace(eye.xyz, view_dir(q / float2(full)), 5, far, 2); if (b.t > 0 && (b.kind & (FACE | HELMET)) && r * dot_ * b.t < reach) return true; } return false; }
float3 grass(uint2 p, float3 d, Hit h, float3 c) {
    if (h.kind & FACE) return c;
    bool ground = (h.kind & GROUND) != 0 || (!(h.kind & PEOPLE) && abs(h.p.y) < 8 && h.n.y > .9); // the logo's and the border's own pieces are field too
    float y0 = ground ? h.p.y : -3.2; if (d.y > -.02 || (!ground && h.p.y > y0 + TALL)) return c; float t = (eye.y - y0) / -d.y; float2 g = eye.xz + d.xz * t; // px: cm for one dot
    float px = t * length(view_dir((float2(p) + float2(.5, 1.5)) / float2(full)) - d); float fade = 1 - smoothstep(2.4, 8, px); if (fade <= 0) return c;
    bool field = abs(g.x) < 2640 && abs(g.y) < 5690; float3 own = c; if (ground) { float gr = own.g / max(max(own.r, own.b), .004); bool rim = abs(g.x) < 2780 && abs(g.y) < 5830; fade *= rim ? 1 : smoothstep(1.02, 1.12, gr); } else if (!field) return c; if (fade <= 0) return c;
    int near = -1; if (ground && !green(own)) { near = beside(p, t + 60) || (px < 1.5 && hair(p, px, t + 60, own)) ? 1 : 0; if (near) return c; } // the edge of a face or a sleeve, not paint
    float lod = log2(max(px * 1.5 / .85, 1)), fl = floor(lod), fr = lod - fl, s = .85 * exp2(fl), stop = ground ? 0 : max(h.p.y - y0, 0), low_ = 1 - saturate(-d.y / .35), mean = lerp(.605, .80, smoothstep(.75, .04, -d.y)); float3 dx = view_dir((float2(p) + float2(1.5, .5)) / float2(full)) - d, dy = view_dir((float2(p) + float2(.5, 1.5)) / float2(full)) - d;
    uint many = px < .10 ? 1 : px < .35 ? 2 : 3; float2 lean = (float2(cell(g / 9), cell(g / 9 + float2(31, 0))) - .5) * .75; float tuft = lerp(.86, 1.14, cell(g / 13)) * lerp(.93, 1.07, cell(g / 55 + 9)); float3 sum = 0; float hits = 0, all = 0; static const float2 at[3] = {float2(-.05, -.33), float2(.33, .17), float2(-.30, .25)};
    [loop] for (uint i = 0; i < many; ++i) { float3 e = d + dx * at[i].x + dy * at[i].y; if (e.y > -.004) continue; float2 q = eye.xz + e.xz * ((eye.y - y0) / -e.y); bool big = fr > at[i].x + .5; float jit = float(hash(p.x + p.y * 8192u + i * 77777u) & 255) / 255; Blade a = blade(q, e, big ? s * 2 : s, jit, stop, lean); all += 1; if (!ground && !a.hit) continue;
        float3 ca; if (px > 2.6 && ground) ca = own; else if (!painted(float3(a.root.x, y0, a.root.y), ground ? own : float3(-9, -9, -9), ca)) { if (ground) ca = own; else if (!painted(float3(g.x, y0, g.y) - float3(d.x, 0, d.z) * 14, float3(-9, -9, -9), ca)) continue; } if (ground && !green(ca)) { if (near < 0) near = beside(p, t + 60) || (px < 1.5 && hair(p, px, t + 60, ca)) ? 1 : 0; if (near) ca = own; } float white = saturate((min(ca.r, min(ca.g, ca.b)) - .2) * 3); if (ground) ca = lerp(own, ca, 1 - smoothstep(.9, 2.6, px)); ca += .011 * (1 - saturate(luma(ca) * 9)) * float3(1, 1.05, .9); /* black paint: its blades still catch some light */
        float k = a.shade / mean * lerp(tuft, 1, white * .7); k = lerp(k, lerp(1, k, .55), white); float sheen = 1 + .35 * low_ * low_ * (1 - white), warm = (a.up - .45) * .30 * (1 - white); sum += ca * k * sheen * float3(1 + warm, 1, 1 - warm * .6); hits += 1; }
    if (hits < .5) return c; float3 o = sum / hits; return ground ? lerp(own, o, fade) : lerp(c, o, hits / max(all, 1)); }

[RootSignature(RS)] [numthreads(8, 8, 1)] void final_main(uint3 id : SV_DispatchThreadID) { // full size: own first ray for sharp edges, light from the four nearest low dots that belong to the same surface
    uint2 p = id.xy; if (any(p >= full)) return; float4 src = Color.Load(int3(p, 0)); float2 uv = (float2(p) + .5) / float2(full);
    if (p2) { float3 v = abs(src.rgb - OldGuide.Load(int3(p, 0)).rgb); if (p1 == 8) { OutFull[p] = float4(v * 8, 1); return; } if (max(v.r, max(v.g, v.b)) > .004) { OutFull[p] = src; return; } } // a menu or a board: left alone
    float3 d = view_dir(uv); Hit h = trace(eye.xyz, d, 5, 60000, 0xff); if (h.t < 0) { OutFull[p] = src; return; }
    float3 c0 = to_lin(src.rgb); if ((flags & 32) && !(flags & 16)) c0 = grass(p, d, h, c0);
    if ((flags & 16) && (h.kind & GROUND)) { // Madden's snow on the game's grey one: only where the picture is snow (little colour, not the cleared lines)
        float hiq = max(src.r, max(src.g, src.b)), loq = min(src.r, min(src.g, src.b)); float cover = smoothstep(.34, .50, hiq) * (1 - smoothstep(.14, .30, (hiq - loq) / max(hiq, .01)));
        float lod = log2(max(h.t / float(full.y) * 1.2 * 512 / 420, 1)); float3 a = Hist.SampleLevel(tile, h.p.xz / 420, lod).rgb * 2, b2 = Hist.SampleLevel(tile, h.p.zx / 1370 + .37, max(lod - 1.7, 0)).rgb * 2; float3 t2 = 1 + (a - 1) * 1.5 + (b2 - 1) * 1.1;
        float l0 = luma(c0), up = max(l0, min(l0 * 1.75, .80)); c0 = lerp(c0, up * max(t2, .4) * float3(.965, .99, 1.04), cover); }
    if (flags & 64) { uint r0 = hash(p.x + p.y * 8192u); OutFull[p] = float4(to_out(c0) + (float(r0 & 255) / 255 - .5) / 1023, src.a); return; }
    float2 f = uv * float2(low) - .5; int2 b = int2(floor(f)); f -= b; float4 L = 0, M = 0; float tot = 0; [unroll] for (int i = 0; i < 4; ++i) { int2 o = int2(i & 1, i >> 1), q = clamp(b + o, 0, int2(low) - 1); float4 g = Guide[q]; float w = ((i & 1) ? f.x : 1 - f.x) * ((i >> 1) ? f.y : 1 - f.y) + .02; w *= g.w < 0 ? 0 : exp(-abs(g.w - h.t) / (1 + h.t * .006)) * pow(saturate(dot(g.xyz * 2 - 1, h.n)), 8) + 1e-5; L += A[q] * w; M += Refl[q] * w; tot += w; }
    if (tot < 1e-7) { OutFull[p] = src; return; } L /= tot; M /= tot; float3 c = c0; float s = (flags & 2) ? saturate(dot(h.n, sun.xyz)) : 0; float sunpart = 0; if (flags & 2) { float share = lerp(.52, .68, sun.w); sunpart = share * s / (1 - share + share * s); } if (h.kind & GROUND) sunpart *= smoothstep(.006, .03, luma(c)); // painted stadium shade has no sun left to take away
    if ((flags & 8) && (h.kind & GROUND)) h.gloss = wet(h.p) * (1 - smoothstep(5000, 9000, h.t));
    float far = 1 - smoothstep(9000, 16000, h.t);
    if (h.kind & FACE) { L.rgb = clamp(lerp(L.rgb, luma(L.rgb).xxx, .6), .8, 1.2); L.a = lerp(1, L.a, .55); } float3 amb = lerp(1, L.rgb, power.x * ((h.kind & FACE) ? .4 : 1)); float3 k = amb * (1 - sunpart) + sunpart * lerp(1, L.a, power.y); k = lerp(1, k, far); if ((h.kind & PEOPLE) && !(h.kind & FACE)) { float3 to = (flags & 2) ? sun.xyz : float3(.25, .93, .25); float over = smoothstep(.86, .99, min(src.r, min(src.g, src.b))); k *= lerp(1, lerp(.42, .93, saturate(.40 + .60 * dot(h.n, to))), over * far); } /* cloth the game burns out to flat white gets its shape back */ float3 o = c * k; if (h.gloss > 0) o += M.rgb * M.a * power.z * far; if (p1 == 7) { bool e7 = false; for (int j = 0; j < 4; ++j) { float2 u2 = (float2(p) + .5 + float2(j == 0 ? 2 : j == 1 ? -2 : 0, j == 2 ? 2 : j == 3 ? -2 : 0)) / float2(full); Hit z = trace(eye.xyz, view_dir(u2), 5, 60000, 0xff); e7 = e7 || (z.t >= 0 && (z.kind & PEOPLE) != (h.kind & PEOPLE)); } OutFull[p] = e7 ? float4(1, .1, .9, 1) : src; return; } if (p1 == 6) { Hit z = trace(h.p + h.n, sun.xyz, 5, 60000, 1); uint k6 = hash(z.id * 7 + 3); o = z.t < 0 ? .02 : float3(k6 & 255, (k6 >> 8) & 255, (k6 >> 16) & 255) / 255; float code = float(z.id) / 255; if (z.t >= 0 && p.y % 64 < 24 && p.x % 512 < 160) o = float3(code, code, code); if (z.t >= 0 && p.y % 64 < 24 && p.x % 512 >= 160 && p.x % 512 < 200) o = z.t / 20000; OutFull[p] = float4(o, 1); return; } if (p1 == 5) { if (abs(uv.x - .5) < .0008) { OutFull[p] = float4(1, .8, 0, 1); return; } if (uv.x < .5) { OutFull[p] = src; return; } } else if (flags & 4) o = p1 == 1 ? L.rgb * .5 : p1 == 2 ? L.aaa : p1 == 3 ? h.n * .5 + .5 : k * .5;
    float3 e = to_out(o); uint r = hash(p.x + p.y * 8192u); OutFull[p] = float4(e + (float(r & 255) / 255 - .5) / 1023, src.a); }
