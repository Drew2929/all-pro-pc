// NFL Prime Time launcher. Plain WPF, no extra downloads. Controller, keyboard and mouse.
using System; using System.Collections.Generic; using System.Diagnostics; using System.Globalization; using System.IO; using System.Linq; using System.Reflection; using System.Runtime.InteropServices; using System.Text; using System.Windows; using System.Windows.Controls; using System.Windows.Input; using System.Windows.Media; using System.Windows.Media.Animation; using System.Windows.Media.Effects; using System.Windows.Media.Imaging; using System.Windows.Shapes; using System.Windows.Threading; using IOPath = System.IO.Path; using System.Threading;
[assembly: AssemblyTitle("NFL Prime Time")] [assembly: AssemblyProduct("NFL Prime Time")] [assembly: AssemblyVersion("1.0.0.0")]

class Choice { public string Label; public string[] Values; public Choice(string l, params string[] v) { Label = l; Values = v; } }
class Setting { public string Name, Help; public string[] Keys; public List<Choice> Choices = new List<Choice>();
  public Setting(string name, string help, string keys, params object[] c) { Name = name; Help = help; Keys = keys.Split(','); foreach (string s in c) { var p = s.Split('='); Choices.Add(new Choice(p[0], p[1].Split('|'))); } } }
class Row { public FrameworkElement View; public Action Enter, Left, Right; public Action<bool> Focus; public string Help; }

class Toml { public string Path; public Dictionary<string, string> V = new Dictionary<string, string>(); List<string> lines = new List<string>();
  public Toml(string p) { Path = p; if (File.Exists(p)) foreach (var l in File.ReadAllLines(p)) { lines.Add(l); var i = l.IndexOf('='); if (i > 0 && !l.TrimStart().StartsWith("#")) V[l.Substring(0, i).Trim()] = l.Substring(i + 1).Trim(); } }
  public string Get(string k, string d) { string v; return V.TryGetValue(k, out v) ? v : d; }
  public void Set(string k, string v) { V[k] = v; for (int i = 0; i < lines.Count; i++) { var e = lines[i].IndexOf('='); if (e > 0 && lines[i].Substring(0, e).Trim() == k) { lines[i] = k + " = " + v; return; } } lines.Add(k + " = " + v); }
  public void Save() { var t = Path + ".new"; File.WriteAllLines(t, lines.ToArray(), new UTF8Encoding(false)); if (File.Exists(Path)) File.Replace(t, Path, Path + ".bak"); else File.Move(t, Path); } }

class App : Application {
  [STAThread] static void Main(string[] a) {
    bool fresh; using (var one = new Mutex(true, "NFLPrimeTimeLauncher", out fresh)) { if (!fresh && a.Length == 0) return; new App().Run(new Win(a)); } } }

class Win : Window {
  [StructLayout(LayoutKind.Sequential)] struct Pad { public uint Packet; public ushort Buttons; public byte LT, RT; public short LX, LY, RX, RY; }
  [DllImport("xinput1_4.dll")] static extern int XInputGetState(int i, out Pad p);
  static readonly string Root = AppDomain.CurrentDomain.BaseDirectory, Bin = IOPath.Combine(Root, "bin"), Game = IOPath.Combine(Bin, "NFL Prime Time Game.exe"), Ini = IOPath.Combine(Root, "launcher.ini");
  static readonly FontFamily Face = new FontFamily("Bahnschrift SemiBold Condensed, Bahnschrift, Segoe UI");
  static readonly FontFamily Text = new FontFamily("Bahnschrift, Segoe UI");
  static readonly Color Blue = Color.FromRgb(40, 140, 255), Red = Color.FromRgb(225, 30, 45);
  readonly Canvas stage = new Canvas { Width = 1280, Height = 720, ClipToBounds = true }; readonly Canvas menu = new Canvas(), page = new Canvas(); readonly TextBlock help = new TextBlock(), status = new TextBlock(), hintB = new TextBlock();
  static readonly string[] Pages = { "franchise", "graphics", "look", "music", "saves" };
  readonly Ellipse dot = new Ellipse(); readonly List<Row> home = new List<Row>(); List<Row> rows; int at; readonly Dictionary<string, int> remember = new Dictionary<string, int>(); string current = "home"; Toml ini; Process game; ScrollViewer scroll; readonly DateTime start = DateTime.Now;

  static readonly Setting[] Graphics = {
    new Setting("Resolution", "How sharp the picture is before it goes to your screen. Higher needs a stronger graphics card.", "resolution_scale", "720p=1", "1440p=2", "4K=3", "5K=4"),
    new Setting("Display", "Fullscreen, or a window.", "fullscreen", "Fullscreen=true", "Window=false"),
    new Setting("Screen shape", "16:9 keeps the picture right. Stretch fills an ultrawide screen but makes players wider.", "present_letterbox", "16:9=true", "Stretch=false"),
    new Setting("V-Sync", "On removes tearing. The game itself runs at up to 60 frames.", "d3d12_allow_variable_refresh_rate_and_tearing", "On=false", "Off=true"),
    new Setting("Ray tracing", "Real shadows, bounced light and helmet reflections, worked out from the game's own 3D scene. You can also change it in the game: Options, Video Settings.", "npt_rt", "Off=0", "On=1", "High=2", "Path tracing=3"),
    new Setting("Sun shadows", "Extra picture shadows. Only with the Accurate render path; ray tracing does this better.", "apf_fx_shadows", "Off=false", "On=true"),
    new Setting("Soft shadows", "Smooth edges on player shadows.", "apf_shadow_filter", "Off=0", "On=1"),
    new Setting("Contact shading", "Darkens corners and folds. Only with the Accurate render path.", "apf_ambient_occlusion", "Off=false", "On=true"),
    new Setting("Bounce light", "Screen bounce light. Only with the Accurate render path.", "apf_fx_bounce", "Off=false", "On=true"),
    new Setting("Bloom", "Bright lights glow a little. Only with the Accurate render path.", "apf_fx_bloom", "Off=false", "On=true"),
    new Setting("Sun shafts", "Beams of light over the stands. Only with the Accurate render path.", "apf_fx_shafts", "Off=false", "On=true"),
    new Setting("Material lighting", "Helmets, cloth and skin each reflect light their own way.", "apf_material_lighting", "Off=0", "On=1"),
    new Setting("Film look", "Softer highlights, like a TV camera.", "apf_fx_filmic", "Off=false", "On=true"),
    new Setting("Color", "The overall color of the picture.", "color_grade_lut", "Off=", "Natural=apf2k8_natural.cube", "Balanced=apf2k8_balanced.cube", "Vivid=apf2k8_vivid.cube", "Vivid Plus=apf2k8_vivid_plus.cube", "Cool Night=apf2k8_cool_night.cube", "Technicolor=apf2k8_technicolor.cube"),
    new Setting("Sharpening", "Brings out jersey and grass detail.", "apf_fx_sharpen", "Off=false", "On=true"),
    new Setting("Edge smoothing", "Removes jagged edges.", "swap_post_effect", "Off=\"none\"", "FXAA=\"fxaa\"", "FXAA Extreme=\"fxaa_extreme\""),
    new Setting("Texture angle", "Keeps the field sharp far away.", "anisotropic_override", "4x=3", "8x=4", "16x=5"),
    new Setting("Texture memory", "More memory means fewer reloads. Ultra is right for a 16 GB card.", "texture_cache_memory_limit_soft,texture_cache_memory_limit_hard", "Standard=384|768", "High=1024|2048", "Ultra=4096|8192"),
    new Setting("Render path", "Fast is right for ray tracing. Accurate adds the picture effects above but costs a lot of speed.", "render_target_path_d3d12", "Accurate=\"rov\"", "Fast=\"rtv\""),
    new Setting("TV network", "The score bug and the cards.", "apf_broadcast_network", "ESPN=0", "FOX=1", "CBS=2", "ABC=3"),
    new Setting("Crowd wears team colors", "The home crowd dresses in the home team's colors.", "apf_crowd_team_colors", "Off=false", "On=true"),
    new Setting("Helmet logo size", "", "apf_helmet_logo_size", "90%=90", "100%=100", "110%=110", "120%=120", "130%=130"),
  };
  // resolution, bounce, bloom, shafts, ao, shadows, sharpen
  static readonly Dictionary<string, string[]> Presets = new Dictionary<string, string[]> {
    { "Smooth", new[] { "npt_rt=0", "resolution_scale=2", "render_target_path_d3d12=\"rtv\"" } },
    { "Ray tracing", new[] { "npt_rt=1", "resolution_scale=3", "render_target_path_d3d12=\"rtv\"" } },
    { "Ray tracing high", new[] { "npt_rt=2", "resolution_scale=3", "render_target_path_d3d12=\"rtv\"" } },
    { "Path tracing", new[] { "npt_rt=3", "resolution_scale=2", "render_target_path_d3d12=\"rtv\"" } },
    { "Picture effects", new[] { "npt_rt=0", "resolution_scale=2", "render_target_path_d3d12=\"rov\"", "apf_fx_shadows=true", "apf_ambient_occlusion=true", "apf_fx_bounce=true", "apf_fx_bloom=true", "apf_fx_shafts=true", "apf_fx_sharpen=true", "apf_material_lighting=1" } } };

  public Win(string[] args) {
    Title = "NFL Prime Time"; WindowStyle = WindowStyle.None; ResizeMode = ResizeMode.CanMinimize; Background = Brushes.Black; WindowStartupLocation = WindowStartupLocation.CenterScreen; FontFamily = Text; UseLayoutRounding = false;
    var wa = SystemParameters.WorkArea; double w = Math.Min(1600, wa.Width * .92), h = w * 9 / 16; if (h > wa.Height * .9) { h = wa.Height * .9; w = h * 16 / 9; } Width = w; Height = h;
    ini = new Toml(Ini); try { Icon = BitmapFrame.Create(Res("icon.ico")); } catch { }
    Content = new Viewbox { Child = stage, Stretch = Stretch.Uniform }; Build(); Show("home");
    MouseLeftButtonDown += (s, e) => { if (e.GetPosition(stage).Y < 40) DragMove(); }; KeyDown += Keys;
    var t = new DispatcherTimer(DispatcherPriority.Input) { Interval = TimeSpan.FromMilliseconds(16) }; t.Tick += (s, e) => Poll(); t.Start();
    if (args.Length >= 2 && args[0] == "--shot") { WindowState = WindowState.Normal; ShowInTaskbar = false; ShowActivated = false; Left = -5000; WindowStartupLocation = WindowStartupLocation.Manual; Loaded += (s, e) => Dispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, new Action(() => { foreach (var p in args.Skip(2)) { Show(p); Snap(args[1] + p + ".png"); } Close(); })); }
  }
  static Stream Res(string n) { return Assembly.GetExecutingAssembly().GetManifestResourceStream(n); }
  static ImageSource Img(string n) { var b = new BitmapImage(); b.BeginInit(); b.StreamSource = Res(n); b.CacheOption = BitmapCacheOption.OnLoad; b.EndInit(); b.Freeze(); return b; }
  static SolidColorBrush Br(byte a, byte r, byte g, byte b) { var x = new SolidColorBrush(Color.FromArgb(a, r, g, b)); x.Freeze(); return x; }
  static TextBlock T(string s, double size, Brush c, bool head) { return new TextBlock { Text = s, FontSize = size, Foreground = c, FontFamily = head ? Face : Text, LayoutTransform = head ? new SkewTransform(-9, 0) : Transform.Identity }; }
  static void Put(Canvas c, UIElement e, double x, double y) { Canvas.SetLeft(e, x); Canvas.SetTop(e, y); c.Children.Add(e); }
  static Polygon Slant(double w, double h, double k, Brush fill, Brush line, double t) { return new Polygon { Points = new PointCollection { new Point(k, 0), new Point(w, 0), new Point(w - k, h), new Point(0, h) }, Fill = fill, Stroke = line, StrokeThickness = t }; }

  void Build() {
    Put(stage, new Image { Source = Img("bg.jpg"), Width = 1280, Height = 720, Stretch = Stretch.Fill }, 0, 0);
    Put(stage, menu, 0, 0); Put(stage, page, 0, 0);
    dot.Width = dot.Height = 11; dot.Fill = Br(255, 70, 220, 90); dot.Effect = new DropShadowEffect { Color = Color.FromRgb(70, 220, 90), BlurRadius = 10, ShadowDepth = 0 }; Put(stage, dot, 40, 691);
    status.FontSize = 15; status.Foreground = Br(255, 200, 212, 228); status.FontFamily = Text; Put(stage, status, 60, 687);
    Hint(980, "A", Color.FromRgb(110, 200, 60), "SELECT", null); Hint(1082, "B", Color.FromRgb(230, 50, 50), "BACK", hintB);
    
    var min = T("—", 18, Brushes.White, false); min.Cursor = Cursors.Hand; min.Padding = new Thickness(10, 0, 10, 4); min.MouseLeftButtonDown += (s, e) => { e.Handled = true; WindowState = WindowState.Minimized; }; Put(stage, min, 1196, 6);
    var x = T("✕", 18, Brushes.White, false); x.Cursor = Cursors.Hand; x.Padding = new Thickness(10, 2, 10, 4); x.MouseLeftButtonDown += (s, e) => { e.Handled = true; Close(); }; Put(stage, x, 1236, 4);
    var mm = T("MAIN MENU", 21, Br(255, 190, 200, 215), true); Put(menu, mm, 50, 214); Put(menu, new Rectangle { Width = 130, Height = 2, Fill = new LinearGradientBrush(Red, Color.FromArgb(0, 225, 30, 45), 0) }, 150, 228);
    double y = 252;
    Item("PLAY NOW", "Start NFL Prime Time.", ref y, Play); Item("FRANCHISE", "Run your team over many seasons.", ref y, () => Show("franchise"));
    Item("GRAPHICS", "Resolution, shadows, lighting and speed.", ref y, () => Show("graphics")); Item("GAME LOOK", "Madden field and extras, on or off.", ref y, () => Show("look"));
    Item("MUSIC", "Your songs in the menus and the stadium.", ref y, () => Show("music")); Item("SAVES", "Back up or open your saves.", ref y, () => Show("saves")); Item("EXIT", "Close the launcher.", ref y, Close);
  }
  void Hint(double x, string k, Color c, string text, TextBlock keep) {
    var g = new Grid { Width = 24, Height = 24 }; g.Children.Add(new Ellipse { Stroke = new SolidColorBrush(c), StrokeThickness = 2 }); var l = T(k, 14, new SolidColorBrush(c), false); l.FontWeight = FontWeights.Bold; l.HorizontalAlignment = HorizontalAlignment.Center; l.VerticalAlignment = VerticalAlignment.Center; g.Children.Add(l); Put(stage, g, x, 684);
    var t = keep ?? new TextBlock(); t.Text = text; t.FontSize = 16; t.Foreground = Brushes.White; t.FontFamily = Face; t.LayoutTransform = new SkewTransform(-9, 0); Put(stage, t, x + 30, 686); }
  void Item(string name, string tip, ref double y, Action go) {
    var c = new Canvas { Width = 330, Height = 50, Background = Brushes.Transparent, Cursor = Cursors.Hand }; var glow = Slant(330, 48, 12, new LinearGradientBrush(Color.FromArgb(235, 8, 50, 120), Color.FromArgb(150, 10, 34, 80), 0), new SolidColorBrush(Blue), 2); glow.Effect = new DropShadowEffect { Color = Blue, BlurRadius = 22, ShadowDepth = 0, Opacity = .95 };
    var tag = Slant(24, 44, 11, new SolidColorBrush(Red), null, 0); Put(c, glow, 0, 0); Put(c, tag, 3, 2); var t = T(name, 25, Brushes.White, true); Put(c, t, 36, 9); var line = new Rectangle { Width = 280, Height = 1, Fill = Br(60, 255, 255, 255) }; Put(c, line, 18, 49);
    var r = new Row { View = c, Enter = go, Help = tip }; r.Focus = on => { glow.Visibility = tag.Visibility = on ? Visibility.Visible : Visibility.Hidden; t.FontSize = on ? 29 : 25; Canvas.SetTop(t, on ? 6 : 9); Canvas.SetLeft(t, on ? 48 : 36); line.Visibility = on ? Visibility.Hidden : Visibility.Visible; };
    int i = home.Count; c.MouseEnter += (s, e) => { if (current == "home") Go(i); }; c.MouseLeftButtonUp += (s, e) => { if (current != "home") { Show("home"); Go(i); } go(); }; home.Add(r); Put(menu, c, 22, y); y += 58; }

  // ---- pages
  Canvas Panel(string title, string sub) {
    page.Children.Clear(); scroll = null; var p = new Canvas { Width = 800, Height = 560 }; var b = new Border { Width = 800, Height = 560, CornerRadius = new CornerRadius(6), Background = new LinearGradientBrush(Color.FromArgb(242, 9, 17, 34), Color.FromArgb(236, 5, 9, 20), 90), BorderBrush = new SolidColorBrush(Blue), BorderThickness = new Thickness(1.5), Effect = new DropShadowEffect { Color = Blue, BlurRadius = 26, ShadowDepth = 0, Opacity = .6 } };
    Put(p, b, 0, 0); Put(p, T(title, 34, Brushes.White, true), 32, 18); Put(p, new Rectangle { Width = 70, Height = 3, Fill = new SolidColorBrush(Red) }, 34, 62); var s = T(sub, 15, Br(255, 165, 182, 205), false); Put(p, s, 34, 72); Put(page, p, 440, 76);
    help.Text = ""; help.FontSize = 15.5; help.TextWrapping = TextWrapping.Wrap; help.Width = 730; help.Foreground = Br(255, 205, 218, 236); help.FontFamily = Text; if (help.Parent != null) ((Canvas)help.Parent).Children.Remove(help); Put(p, new Rectangle { Width = 736, Height = 1, Fill = Br(70, 255, 255, 255) }, 32, 500); Put(p, help, 34, 509); return p; }
  StackPanel List(Canvas p, double top, double height) { var sp = new StackPanel(); scroll = new ScrollViewer { Width = 752, Height = height, Content = sp, VerticalScrollBarVisibility = ScrollBarVisibility.Hidden, Focusable = false }; Put(p, scroll, 24, top); return sp; }
  Row Line(StackPanel sp, string name, Func<string> value, Action enter, Action<int> step, string tip) {
    var g = new Grid { Height = 38, Width = 748, Background = Brushes.Transparent, Cursor = Cursors.Hand }; var bg = new Border { CornerRadius = new CornerRadius(3), Background = new LinearGradientBrush(Color.FromArgb(230, 14, 74, 170), Color.FromArgb(120, 12, 44, 100), 0), BorderBrush = new SolidColorBrush(Blue), BorderThickness = new Thickness(1.2) }; g.Children.Add(bg);
    var n = T(name, 19, Brushes.White, false); n.Margin = new Thickness(16, 0, 0, 0); n.VerticalAlignment = VerticalAlignment.Center; g.Children.Add(n); TextBlock v = null;
    if (value != null) { var d = new DockPanel { Width = 270, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 10, 0) };
      if (step != null) { var l = T("◀", 14, Br(255, 120, 170, 255), false); l.Padding = new Thickness(10, 8, 10, 8); DockPanel.SetDock(l, Dock.Left); l.MouseLeftButtonUp += (s, e) => { e.Handled = true; step(-1); }; d.Children.Add(l); var rr = T("▶", 14, Br(255, 120, 170, 255), false); rr.Padding = new Thickness(10, 8, 10, 8); DockPanel.SetDock(rr, Dock.Right); rr.MouseLeftButtonUp += (s, e) => { e.Handled = true; step(1); }; d.Children.Add(rr); }
      v = T(value(), 19, Br(255, 255, 214, 90), false); v.TextAlignment = TextAlignment.Center; v.VerticalAlignment = VerticalAlignment.Center; d.Children.Add(v); g.Children.Add(d); }
    var r = new Row { View = g, Help = tip }; Action fresh = () => { if (v != null) v.Text = value(); }; r.Enter = () => { if (enter != null) enter(); else if (step != null) step(1); fresh(); }; if (step != null) { r.Left = () => { step(-1); fresh(); }; r.Right = () => { step(1); fresh(); }; }
    r.Focus = on => { bg.Visibility = on ? Visibility.Visible : Visibility.Hidden; fresh(); }; int i = rows.Count; g.MouseEnter += (s, e) => Go(i); g.MouseLeftButtonUp += (s, e) => { r.Enter(); foreach (var q in rows) q.Focus(q == rows[at]); }; rows.Add(r); sp.Children.Add(g); return r; }
  void Head(StackPanel sp, string s) { var t = T(s, 15, new SolidColorBrush(Blue), true); t.Margin = new Thickness(16, 8, 0, 3); sp.Children.Add(t); }

  void Show(string name) {
    if (rows != null) remember[current] = at; current = name; hintB.Text = name == "home" ? "EXIT" : "BACK"; menu.Opacity = name == "home" ? 1 : .55;
    if (name == "home") { page.Children.Clear(); rows = home; } else if (Pages.Contains(name)) foreach (var h in home) h.Focus(h == home[Array.IndexOf(Pages, name) + 1]); if (name != "home") { rows = new List<Row>(); if (name == "graphics") GraphicsPage(); if (name == "look") LookPage(); if (name == "music") MusicPage(); if (name == "saves") SavesPage(); if (name == "franchise") FranchisePage(); page.BeginAnimation(OpacityProperty, new DoubleAnimation(.2, 1, TimeSpan.FromMilliseconds(140))); }
    int a; at = 0; remember.TryGetValue(name, out a); foreach (var r in rows) r.Focus(false); Go(Math.Min(a, rows.Count - 1)); Ready(); }
  void Go(int i) { if (rows.Count == 0 || i < 0 || i >= rows.Count) return; rows[at].Focus(false); at = i; rows[at].Focus(true); help.Text = rows[at].Help ?? ""; if (scroll != null && current != "home") rows[at].View.BringIntoView(); }

  string Lut(string file) { return file == "" ? "\"\"" : "\"" + IOPath.Combine(Bin, "data", "grading", file).Replace('\\', '/') + "\""; }
  int Index(Setting s, Toml v) { for (int i = 0; i < s.Choices.Count; i++) { bool same = true; for (int k = 0; k < s.Keys.Length; k++) { var have = v.Get(s.Keys[k], ""); var want = s.Choices[i].Values[k]; if (s.Keys[k] == "color_grade_lut") { if (want == "" ? have != "\"\"" && have != "" : !have.EndsWith("/" + want + "\"")) same = false; } else { double x, y; if (have != want && !(double.TryParse(have, NumberStyles.Any, CultureInfo.InvariantCulture, out x) && double.TryParse(want, NumberStyles.Any, CultureInfo.InvariantCulture, out y) && x == y)) same = false; } } if (same) return i; } return -1; }
  void GraphicsPage() {
    var p = Panel("GRAPHICS", "Changes are saved right away and used the next time the game starts."); var sp = List(p, 98, 396); var v = new Toml(IOPath.Combine(Bin, "video.toml")); var names = Presets.Keys.ToArray();
    Func<string> which = () => { foreach (var n in names) if (Presets[n].All(q => { var e = q.IndexOf('='); return v.Get(q.Substring(0, e), "") == q.Substring(e + 1); })) return n; return "Your own"; };
    Head(sp, "PRESET"); Line(sp, "Preset", which, null, d => { int i = Array.IndexOf(names, which()); i = i < 0 ? (d > 0 ? 0 : names.Length - 1) : (i + d + names.Length) % names.Length; foreach (var q in Presets[names[i]]) { var e = q.IndexOf('='); v.Set(q.Substring(0, e), q.Substring(e + 1)); } Save(v); foreach (var r in rows) r.Focus(r == rows[at]); }, "Ray tracing is the one to use on this PC. Smooth is for weaker cards.");
    var heads = new Dictionary<string, string> { { "Resolution", "DISPLAY" }, { "Ray tracing", "LIGHTING" }, { "Color", "PICTURE" }, { "Texture angle", "SPEED AND MEMORY" }, { "TV network", "TV AND STADIUM" } };
    foreach (var s0 in Graphics) { var s = s0; if (heads.ContainsKey(s.Name)) Head(sp, heads[s.Name]);
      Line(sp, s.Name, () => { int i = Index(s, v); return i < 0 ? "Custom" : s.Choices[i].Label; }, null, d => { int n = s.Choices.Count, i = Index(s, v); i = i < 0 ? 0 : (i + d + n) % n; for (int k = 0; k < s.Keys.Length; k++) v.Set(s.Keys[k], s.Keys[k] == "color_grade_lut" ? Lut(s.Choices[i].Values[k]) : s.Choices[i].Values[k]); Save(v); }, s.Help); } }
  void Save(Toml t) { try { t.Save(); } catch (Exception e) { Say("Could not save: " + e.Message); } }
  void Toggle(StackPanel sp, string name, string key, string def, string tip, params string[] labels) { Line(sp, name, () => { int i; int.TryParse(ini.Get(key, def), out i); return labels[Math.Max(0, Math.Min(labels.Length - 1, i))]; }, null, d => { int i; int.TryParse(ini.Get(key, def), out i); ini.Set(key, ((i + d + labels.Length) % labels.Length).ToString()); Save(ini); }, tip); }
  void LookPage() { var p = Panel("GAME LOOK", "Extra looks for the game. Turn one off if you ever see something wrong."); var sp = List(p, 104, 390); foreach (var l in File.Exists(IOPath.Combine(Root, "looks.txt")) ? File.ReadAllLines(IOPath.Combine(Root, "looks.txt")) : new string[0]) { var f = l.Split('|'); if (f.Length < 5 || l.StartsWith("#")) continue; if (f[1].StartsWith("dir:")) { FolderToggle(sp, f); continue; } Toggle(sp, f[0], f[1], f[2], f[3], f.Skip(4).ToArray()); }
    Line(sp, "Open the picture folder", null, () => Open(IOPath.Combine(Bin, "textures", "packs")), null, "Every uniform, logo and field picture the game uses."); if (File.Exists(IOPath.Combine(Root, "APF 2K8 LE - Texture and Asset Editor.exe"))) Line(sp, "Open the art editor", null, () => Open(IOPath.Combine(Root, "APF 2K8 LE - Texture and Asset Editor.exe")), null, "Change logos and uniforms with buttons."); }
  // a folder is on under its own name and off with _ in front (the game skips those)
  void FolderToggle(StackPanel sp, string[] f) {
    var on = IOPath.Combine(Root, f[1].Substring(4).Replace('/', '\\')); var off = IOPath.Combine(IOPath.GetDirectoryName(on), "_" + IOPath.GetFileName(on));
    Line(sp, f[0], () => Directory.Exists(on) ? f[5] : Directory.Exists(off) ? f[4] : "Not installed", null, d => { if (Running()) { Say("Close the game first."); return; } try { if (Directory.Exists(on)) Directory.Move(on, off); else if (Directory.Exists(off)) Directory.Move(off, on); } catch (Exception e) { Say(e.Message); } }, f[3]); }
  void MusicPage() { var p = Panel("MUSIC", "Songs play in the menus, in the stadium and on the broadcast."); var sp = List(p, 104, 390); var d = IOPath.Combine(Root, "music"); int n = Directory.Exists(d) ? Directory.GetFiles(d, "*.mp3").Length : 0; Line(sp, "Songs", () => n.ToString(), () => Open(d), null, "Copy MP3 files into this folder to add songs."); Line(sp, "Open the music folder", null, () => Open(d), null, "Copy MP3 files into this folder to add songs."); var ed = IOPath.Combine(Root, "APF 2K8 LE - Custom Music Editor.exe"); if (File.Exists(ed)) Line(sp, "Edit the playlist", null, () => Run(ed, "--music \"" + d + "\""), null, "Choose which songs play where."); }
  void SavesPage() { var p = Panel("SAVES", "Your roster, seasons, settings and profile."); var sp = List(p, 104, 390); var d = IOPath.Combine(Bin, "saves", "B13EBABEBABEBABE"); var b = IOPath.Combine(Root, "save backups"); Func<string> last = () => { var x = Directory.Exists(b) ? Directory.GetDirectories(b).OrderBy(q => q).LastOrDefault() : null; return x == null ? "none yet" : IOPath.GetFileName(x); };
    Line(sp, "Back up now", last, () => { if (Running()) { Say("Close the game first, then back up."); return; } var to = IOPath.Combine(b, DateTime.Now.ToString("yyyy-MM-dd HH.mm.ss")); Copy(d, to); Say("Backup made."); }, null, "Copies everything into the folder \"save backups\". Nothing is ever deleted."); Line(sp, "Open the save folder", null, () => Open(d), null, "The game's own save files."); Line(sp, "Open the backups", null, () => { Directory.CreateDirectory(b); Open(b); }, null, "To bring one back, close the game and copy its files over the save folder."); }
  void FranchisePage() { var p = Panel("FRANCHISE", "32 teams, your 2026 rosters."); var sp = List(p, 104, 390); Line(sp, "Play a season", null, Play, null, "In the game choose Season, then New, pick your team and the 2026 schedule. All 32 teams, 17 weeks, playoffs and Super Bowl LXI."); var f = IOPath.Combine(Root, "franchise", "Franchise.vbs"); if (File.Exists(f)) Line(sp, "Open the franchise office", null, () => { if (Running()) { Say("Close the game first. The office changes the same roster."); return; } Run("wscript.exe", "\"" + f + "\""); }, null, "Offseason: contracts, free agents, the draft, player growth and next year's roster."); }
  static void Copy(string a, string b) { Directory.CreateDirectory(b); foreach (var f in Directory.GetFiles(a)) File.Copy(f, IOPath.Combine(b, IOPath.GetFileName(f))); foreach (var d in Directory.GetDirectories(a)) Copy(d, IOPath.Combine(b, IOPath.GetFileName(d))); }
  void Open(string f) { Run(f, ""); }
  void Run(string f, string a) { try { Process.Start(new ProcessStartInfo(f, a) { UseShellExecute = true, WorkingDirectory = Root }); } catch (Exception e) { Say(e.Message); } }

  // ---- the game
  static readonly string[] Need = { "default.xex", "0A", "0B", "1A", "1B" };
  bool Running() { return Process.GetProcessesByName("NFL Prime Time Game").Any(p => p.Id != Process.GetCurrentProcess().Id && SafePath(p) == Game); }
  static string SafePath(Process p) { try { return p.MainModule.FileName; } catch { return ""; } }
  string Data() { int i; int.TryParse(ini.Get("madden_look", "0"), out i); var m = IOPath.Combine(Root, "assets-madden"); return i > 0 && Need.All(n => File.Exists(IOPath.Combine(m, n))) ? m : IOPath.Combine(Root, "assets"); }
  void Ready() { if ((DateTime.Now - said).TotalSeconds < 5) return; bool ok = File.Exists(Game) && Need.All(n => File.Exists(IOPath.Combine(Root, "assets", n))); bool on = game != null && !game.HasExited; dot.Fill = ok ? Br(255, 70, 220, 90) : Br(255, 235, 60, 60); status.Text = on ? "The game is running" : ok ? "Ready to play" : "Game files are missing"; }
  DateTime said = DateTime.MinValue; void Say(string s) { status.Text = s; said = DateTime.Now; }
  void Play() {
    if (Running() || (game != null && !game.HasExited)) { Say("The game is already running."); return; } if (!File.Exists(Game)) { Ready(); return; }
    var x = new StringBuilder(); foreach (var l in File.Exists(IOPath.Combine(Root, "looks.txt")) ? File.ReadAllLines(IOPath.Combine(Root, "looks.txt")) : new string[0]) { var f = l.Split('|'); if (l.StartsWith("#") || f.Length < 5 || !f[1].StartsWith("--")) continue; int i; int.TryParse(ini.Get(f[1], f[2]), out i); x.Append(' ').Append(f[1].Contains("=") ? (i > 0 ? f[1] : "") : f[1] + "=" + i); }
    var a = "--game_data_root \"" + Data() + "\" --gpu_plugin xenos --no-readback_memexport --use_fuzzy_alpha_epsilon --no-gamma_render_target_as_unorm16" + x;
    try { game = Process.Start(new ProcessStartInfo(Game, a) { UseShellExecute = false, WorkingDirectory = Bin }); game.EnableRaisingEvents = true; Say("Starting..."); game.Exited += (s, e) => Dispatcher.BeginInvoke(new Action(() => { WindowState = WindowState.Normal; Activate(); int c = game.ExitCode; if (c != 0) Say("The game closed with an error (" + c.ToString("X") + ")."); else { said = DateTime.MinValue; Ready(); } })); var t = new DispatcherTimer { Interval = TimeSpan.FromSeconds(3) }; t.Tick += (s, e) => { t.Stop(); if (game != null && !game.HasExited) WindowState = WindowState.Minimized; }; t.Start(); } catch (Exception e) { Say(e.Message); } }

  // ---- input
  void Move(int d) { if (rows.Count > 0) Go((at + d + rows.Count) % rows.Count); }
  void Enter() { if (rows.Count > 0 && rows[at].Enter != null) { var r = rows[at]; r.Enter(); } }
  void Back() { if (current == "home") Go(home.Count - 1); else Show("home"); }
  void Keys(object s, KeyEventArgs e) { switch (e.Key) { case Key.Down: Move(1); break; case Key.Up: Move(-1); break; case Key.Left: if (rows[at].Left != null) rows[at].Left(); break; case Key.Right: if (rows[at].Right != null) rows[at].Right(); break; case Key.Enter: case Key.Space: Enter(); break; case Key.Escape: case Key.Back: Back(); break; default: return; } e.Handled = true; }
  ushort before; DateTime again = DateTime.MaxValue; int tick; bool pad = true;
  void Poll() {
    if (++tick % 60 == 0) Ready(); if (!pad || !IsActive || WindowState == WindowState.Minimized) { before = 0xFFFF; return; }
    ushort b = 0; try { for (int i = 0; i < 4; i++) { Pad p; if (XInputGetState(i, out p) != 0) continue; b |= p.Buttons; if (p.LY > 18000) b |= 1; if (p.LY < -18000) b |= 2; if (p.LX < -18000) b |= 4; if (p.LX > 18000) b |= 8; } } catch { pad = false; return; }
    ushort hit = (ushort)(b & ~before); if ((b & 15) != 0 && (b & 15) == (before & 15)) { if (DateTime.Now > again) { hit |= (ushort)(b & 15); again = DateTime.Now.AddMilliseconds(90); } } else again = DateTime.Now.AddMilliseconds(380); before = b;
    if ((hit & 1) != 0) Move(-1); if ((hit & 2) != 0) Move(1); if ((hit & 4) != 0 && rows[at].Left != null) rows[at].Left(); if ((hit & 8) != 0 && rows[at].Right != null) rows[at].Right(); if ((hit & 0x1010) != 0) Enter(); else if ((hit & 0x2000) != 0) Back(); }
  void Snap(string f) { page.BeginAnimation(OpacityProperty, null); UpdateLayout(); var r = new RenderTargetBitmap(1280, 720, 96, 96, PixelFormats.Pbgra32); var v = new DrawingVisual(); using (var d = v.RenderOpen()) d.DrawRectangle(new VisualBrush(stage), null, new Rect(0, 0, 1280, 720)); r.Render(v); var e = new PngBitmapEncoder(); e.Frames.Add(BitmapFrame.Create(r)); using (var s = File.Create(f)) e.Save(s); }
}
