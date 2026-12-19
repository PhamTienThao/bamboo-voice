// BAMBOO Voice - trinh khoi dong (chay may chu an, mo cua so ung dung, bieu tuong khay he thong)
// Bien dich: csc /target:winexe /win32icon:bamboo.ico /out:"BAMBOO Voice.exe" Launcher.cs
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("BAMBOO Voice")]
[assembly: System.Reflection.AssemblyProduct("BAMBOO Voice")]
[assembly: System.Reflection.AssemblyVersion("1.0.2.0")]

namespace OmniVoiceStudio
{
    static class Program
    {
        public const int Port = 8011;
        public static string Url = "http://127.0.0.1:" + Port;
        public static string AppDir = Path.GetDirectoryName(Application.ExecutablePath);

        [STAThread]
        static void Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            bool created;
            using (Mutex m = new Mutex(true, "OmniVoiceStudio_Launcher_v2", out created))
            {
                if (!created)
                {
                    // Da co mot ban dang chay -> chi mo cua so
                    if (WaitServer(8)) { OpenWindow(); return; }
                    // Ban kia bi treo (con giu khoa nhung may chu khong tra loi) -> tat no roi khoi dong lai tu dau
                    int me = Process.GetCurrentProcess().Id;
                    foreach (Process p in Process.GetProcessesByName(Path.GetFileNameWithoutExtension(Application.ExecutablePath)))
                    {
                        try { if (p.Id != me) { p.Kill(); p.WaitForExit(5000); } } catch { }
                    }
                    try { if (!m.WaitOne(8000)) return; } catch (AbandonedMutexException) { }
                }
                Application.Run(new TrayApp());
            }
        }

        public static bool Ping()
        {
            try
            {
                HttpWebRequest r = (HttpWebRequest)WebRequest.Create(Url + "/api/ping");
                r.Timeout = 1500;
                r.Proxy = null;
                using (WebResponse resp = r.GetResponse())
                using (StreamReader sr = new StreamReader(resp.GetResponseStream()))
                    return sr.ReadToEnd().Contains("omnivoice-studio");
            }
            catch { return false; }
        }

        public static bool WaitServer(int seconds)
        {
            for (int i = 0; i < seconds * 2; i++) { if (Ping()) return true; Thread.Sleep(500); }
            return false;
        }

        public static string FindBrowser()
        {
            string[] bases = {
                Environment.GetEnvironmentVariable("ProgramFiles(x86)"),
                Environment.GetEnvironmentVariable("ProgramFiles"),
                Environment.GetEnvironmentVariable("LOCALAPPDATA") };
            string[] rel = { @"Microsoft\Edge\Application\msedge.exe", @"Google\Chrome\Application\chrome.exe", @"CocCoc\Browser\Application\browser.exe" };
            foreach (string r in rel)
                foreach (string b in bases)
                {
                    if (string.IsNullOrEmpty(b)) continue;
                    string p = Path.Combine(b, r);
                    if (File.Exists(p)) return p;
                }
            return null;
        }

        public static void OpenWindow()
        {
            string exe = FindBrowser();
            try
            {
                if (exe != null)
                {
                    string prof = Path.Combine(AppDir, "webview");
                    Process.Start(new ProcessStartInfo(exe,
                        "--app=" + Url + " --user-data-dir=\"" + prof + "\" --window-size=1440,920 --disk-cache-size=52428800 --no-first-run --no-default-browser-check --disable-component-update --disable-features=Translate")
                    { UseShellExecute = false });
                }
                else Process.Start(Url);
            }
            catch { try { Process.Start(Url); } catch { } }
        }

        public static void OpenPath(string p)
        {
            try { Directory.CreateDirectory(p); Process.Start("explorer.exe", "\"" + p + "\""); } catch { }
        }
    }

    class Splash : Form
    {
        Label msg;
        public Splash()
        {
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            Size = new Size(420, 150);
            BackColor = Color.White;
            ShowInTaskbar = true;
            Text = "BAMBOO Voice";
            TopMost = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            Panel bar = new Panel { Dock = DockStyle.Left, Width = 8, BackColor = Color.FromArgb(99, 102, 241) };
            Label title = new Label { Text = "BAMBOO Voice", Font = new Font("Segoe UI Semibold", 16f), AutoSize = true, Location = new Point(32, 26), ForeColor = Color.FromArgb(23, 26, 36) };
            msg = new Label { Text = "Đang khởi động…", Font = new Font("Segoe UI", 10f), AutoSize = false, Size = new Size(370, 44), Location = new Point(34, 68), ForeColor = Color.FromArgb(106, 113, 132) };
            ProgressBar pb = new ProgressBar { Style = ProgressBarStyle.Marquee, MarqueeAnimationSpeed = 25, Location = new Point(34, 114), Size = new Size(352, 6) };
            Controls.Add(bar); Controls.Add(title); Controls.Add(msg); Controls.Add(pb);
            Paint += delegate (object s, PaintEventArgs e) { e.Graphics.DrawRectangle(new Pen(Color.FromArgb(227, 230, 238)), 0, 0, Width - 1, Height - 1); };
        }
        public void SetText(string t) { if (InvokeRequired) BeginInvoke(new Action<string>(SetText), t); else msg.Text = t; }
    }

    class TrayApp : ApplicationContext
    {
        NotifyIcon tray;
        Process server;
        Splash splash;
        bool quitting;
        string logDir;
        Control ui;

        public TrayApp()
        {
            ui = new Control();
            ui.CreateControl();
            IntPtr hnd = ui.Handle;
            logDir = Path.Combine(Program.AppDir, "logs");
            Directory.CreateDirectory(logDir);
            tray = new NotifyIcon();
            try { tray.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { tray.Icon = SystemIcons.Application; }
            tray.Text = "BAMBOO Voice";
            ContextMenuStrip menu = new ContextMenuStrip();
            menu.Items.Add("Mở BAMBOO Voice", null, delegate { Program.OpenWindow(); }).Font = new Font(menu.Font, FontStyle.Bold);
            menu.Items.Add("Mở thư mục kết quả", null, delegate { Program.OpenPath(Path.Combine(Program.AppDir, "outputs")); });
            menu.Items.Add("Mở thư mục giọng", null, delegate { Program.OpenPath(Path.Combine(Program.AppDir, "voices")); });
            menu.Items.Add("Xem nhật ký lỗi", null, delegate { Program.OpenPath(logDir); });
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Thoát BAMBOO Voice", null, delegate { Quit(); });
            tray.ContextMenuStrip = menu;
            tray.DoubleClick += delegate { Program.OpenWindow(); };
            tray.Visible = true;

            splash = new Splash();
            splash.Show();
            Thread t = new Thread(Start) { IsBackground = true };
            t.Start();
        }

        string FindPython()
        {
            string p1 = Path.Combine(Program.AppDir, @"runtime\python.exe");
            if (File.Exists(p1)) return p1;
            string p2 = Path.Combine(Program.AppDir, @"app\.venv\Scripts\python.exe");
            if (File.Exists(p2)) return p2;
            return null;
        }

        bool ModelsReady()
        {
            return File.Exists(Path.Combine(Program.AppDir, "models.ok"))
                && File.Exists(Path.Combine(Program.AppDir, @"models\OmniVoice\config.json"));
        }

        void UI(Action a)
        {
            ui.BeginInvoke(a);
        }

        void Start()
        {
            try
            {
                if (Program.Ping())
                {
                    UI(delegate { CloseSplash(); Program.OpenWindow(); });
                    UI(delegate { tray.ShowBalloonTip(3000, "BAMBOO Voice", "Ứng dụng đã chạy sẵn.", ToolTipIcon.Info); });
                    return;
                }
                string py = FindPython();
                if (py == null || !ModelsReady())
                {
                    splash.SetText("Chưa cài xong thư viện hoặc model — đang mở trình cài đặt/sửa lỗi (cần Internet)…");
                    RunInstaller();
                    py = FindPython();
                    if (py == null || !ModelsReady())
                    {
                        Fail("Cài đặt chưa hoàn tất. Hãy kiểm tra Internet rồi mở lại BAMBOO Voice.\n\nChi tiết: " + Path.Combine(Program.AppDir, "install.log"));
                        return;
                    }
                }
                splash.SetText("Đang khởi động máy chủ giọng nói…\nLần đầu có thể mất 20–60 giây.");
                try { File.WriteAllText(Path.Combine(Program.AppDir, "launcher_version.txt"), LauncherVersion); } catch { }
                StartServer(py);
                for (int i = 0; i < 600; i++)
                {
                    if (server.HasExited)
                    {
                        if (RollbackUpdate()) { splash.SetText("Bản cập nhật bị lỗi — đang quay về bản trước…"); StartServer(py); i = 0; continue; }
                        ServerDied(); return;
                    }
                    if (Program.Ping()) break;
                    Thread.Sleep(500);
                }
                if (!Program.Ping()) { Fail("Máy chủ không phản hồi. Xem nhật ký trong thư mục logs."); return; }
                UI(delegate { CloseSplash(); Program.OpenWindow(); });
                UI(delegate { tray.ShowBalloonTip(4000, "BAMBOO Voice đang chạy", "Đóng cửa sổ ứng dụng vẫn giữ BAMBOO Voice chạy ở đây. Bấm đúp biểu tượng để mở lại, chuột phải để thoát.", ToolTipIcon.Info); });
                while (true)
                {
                    server.WaitForExit();
                    if (quitting) break;
                    if (server.ExitCode == 3) { StartServer(py); continue; } // "Khoi dong lai de cap nhat"
                    if (server.ExitCode == 0) UI(delegate { Quit(); });       // nguoi dung bam "Thoat ung dung"
                    else if (RollbackUpdate()) { StartServer(py); continue; }  // ban cap nhat moi loi -> quay ve ban truoc
                    else ServerDied();
                    break;
                }
            }
            catch (Exception ex) { Fail("Lỗi khởi động: " + ex.Message); }
        }

        void RunInstaller()
        {
            string ps1 = Path.Combine(Program.AppDir, "install.ps1");
            if (!File.Exists(ps1)) return;
            ProcessStartInfo si = new ProcessStartInfo("powershell.exe",
                "-NoProfile -ExecutionPolicy Bypass -File \"" + ps1 + "\" -AppDir \"" + Program.AppDir + "\"");
            si.UseShellExecute = false;
            Process p = Process.Start(si);
            p.WaitForExit();
        }

        void StartServer(string py)
        {
            string log = Path.Combine(logDir, "studio.log");
            ProcessStartInfo si = new ProcessStartInfo(py);
            si.Arguments = "\"" + Path.Combine(Program.AppDir, @"studio\server.py") + "\" --port " + Program.Port
                + " --data-dir \"" + Program.AppDir + "\""
                + " --model \"" + Path.Combine(Program.AppDir, @"models\OmniVoice") + "\""
                + " --asr-model \"" + Path.Combine(Program.AppDir, @"models\whisper-large-v3-turbo") + "\""
                + " --log-file \"" + log + "\"";
            si.WorkingDirectory = Program.AppDir;
            si.UseShellExecute = false;
            si.CreateNoWindow = true;
            si.RedirectStandardOutput = true;
            si.RedirectStandardError = true;
            si.StandardOutputEncoding = Encoding.UTF8;
            si.StandardErrorEncoding = Encoding.UTF8;
            si.EnvironmentVariables["HF_HOME"] = Path.Combine(Program.AppDir, "models");
            si.EnvironmentVariables["HF_HUB_OFFLINE"] = "1";
            si.EnvironmentVariables["TRANSFORMERS_OFFLINE"] = "1";
            si.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            si.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
            si.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
            si.EnvironmentVariables["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1";
            si.EnvironmentVariables["OVS_LAUNCHER"] = "1";
            string consoleLog = Path.Combine(logDir, "console.log");
            StreamWriter w = new StreamWriter(new FileStream(consoleLog, FileMode.Create, FileAccess.Write, FileShare.ReadWrite), new UTF8Encoding(false));
            w.AutoFlush = true;
            server = new Process();
            server.StartInfo = si;
            DataReceivedEventHandler h = delegate (object s, DataReceivedEventArgs e) { if (e.Data != null) lock (w) { w.WriteLine(e.Data); } };
            server.OutputDataReceived += h;
            server.ErrorDataReceived += h;
            server.Start();
            server.BeginOutputReadLine();
            server.BeginErrorReadLine();
        }

        string Tail(string path, int n)
        {
            try
            {
                using (FileStream fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                using (StreamReader sr = new StreamReader(fs, Encoding.UTF8))
                {
                    List<string> lines = new List<string>(sr.ReadToEnd().Split('\n'));
                    return string.Join("\n", lines.GetRange(Math.Max(0, lines.Count - n), Math.Min(n, lines.Count)).ToArray());
                }
            }
            catch { return ""; }
        }

        const string LauncherVersion = "1.0.2";

        // Vua cap nhat tu GitHub (con file update_pending.json) ma may chu chet -> chep studio.prev ve, chay lai ban cu.
        bool RollbackUpdate()
        {
            string pend = Path.Combine(Program.AppDir, "update_pending.json");
            string prev = Path.Combine(Program.AppDir, "studio.prev");
            string cur = Path.Combine(Program.AppDir, "studio");
            if (!File.Exists(pend) || !File.Exists(Path.Combine(prev, "server.py"))) return false;
            try
            {
                foreach (string f in Directory.GetFiles(prev, "*", SearchOption.AllDirectories))
                {
                    string rel = f.Substring(prev.Length).TrimStart('\\');
                    if (rel.Contains("__pycache__")) continue;
                    string dst = Path.Combine(cur, rel);
                    Directory.CreateDirectory(Path.GetDirectoryName(dst));
                    File.Copy(f, dst, true);
                }
                File.Delete(pend);
                try { File.WriteAllText(Path.Combine(Program.AppDir, "update", "rolled_back.txt"), DateTime.Now.ToString("s")); } catch { }
                return true;
            }
            catch { return false; }
        }

        void ServerDied()
        {
            Thread.Sleep(500);
            string tail = Tail(Path.Combine(logDir, "console.log"), 18);
            Fail("BAMBOO Voice đã dừng do lỗi.\n\n" + tail + "\n\nNhật ký đầy đủ: " + logDir);
        }

        void Fail(string m)
        {
            UI(delegate
            {
                CloseSplash();
                MessageBox.Show(m, "BAMBOO Voice", MessageBoxButtons.OK, MessageBoxIcon.Error);
                Quit();
            });
        }

        void CloseSplash()
        {
            if (splash != null && !splash.IsDisposed) { splash.Close(); }
        }

        void KillTree(int pid)
        {
            try
            {
                Process k = Process.Start(new ProcessStartInfo("taskkill", "/T /F /PID " + pid) { CreateNoWindow = true, UseShellExecute = false });
                k.WaitForExit(5000);
            }
            catch { }
        }

        void Quit()
        {
            quitting = true;
            try { if (server != null && !server.HasExited) KillTree(server.Id); } catch { }
            tray.Visible = false;
            tray.Dispose();
            ExitThread();
            Environment.Exit(0);
        }
    }
}
