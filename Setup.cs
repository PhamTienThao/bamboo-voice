// BAMBOO Voice - trinh cai dat (giai nen goi ung dung + tai thu vien/model qua Internet)
// Bien dich: csc /target:winexe /win32icon:bamboo.ico /resource:payload.zip,payload.zip
//            /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /out:Setup.exe Setup.cs
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Cài đặt BAMBOO Voice")]
[assembly: AssemblyProduct("BAMBOO Voice")]
[assembly: AssemblyVersion("1.0.1.0")]

namespace OmniVoiceSetup
{
    static class Program
    {
        public const string Version = "1.0.1";
        [STAThread]
        static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupForm());
        }
    }

    class SetupForm : Form
    {
        TextBox dirBox, logBox;
        Button browseBtn, installBtn, closeBtn, openBtn;
        CheckBox desktopChk;
        ProgressBar bar;
        Label stepLbl, infoLbl;
        Panel page1, page2;
        bool running;
        string appDir;

        static readonly Color Primary = Color.FromArgb(79, 70, 229);
        static readonly Color Muted = Color.FromArgb(106, 113, 132);

        public SetupForm()
        {
            Text = "Cài đặt BAMBOO Voice " + Program.Version;
            ClientSize = new Size(640, 470);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.White;
            Font = new Font("Segoe UI", 9.5f);
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            Panel head = new Panel { Dock = DockStyle.Top, Height = 84, BackColor = Primary };
            Label t1 = new Label { Text = "BAMBOO Voice", ForeColor = Color.White, Font = new Font("Segoe UI Semibold", 18f), AutoSize = true, Location = new Point(24, 14) };
            Label t2 = new Label { Text = "Giọng nói AI tiếng Việt · nhân bản giọng · tạo hàng loạt", ForeColor = Color.FromArgb(224, 225, 255), AutoSize = true, Location = new Point(27, 52) };
            head.Controls.Add(t1); head.Controls.Add(t2);
            Controls.Add(head);

            // --- Trang 1: chon thu muc ---
            page1 = new Panel { Location = new Point(0, 84), Size = new Size(640, 386) };
            Label l1 = new Label { Text = "Thư mục cài đặt", Font = new Font("Segoe UI Semibold", 10f), AutoSize = true, Location = new Point(24, 22) };
            dirBox = new TextBox { Location = new Point(26, 48), Size = new Size(480, 26), Text = DefaultDir() };
            browseBtn = new Button { Text = "Chọn…", Location = new Point(514, 46), Size = new Size(98, 30) };
            browseBtn.Click += delegate
            {
                using (FolderBrowserDialog d = new FolderBrowserDialog { Description = "Chọn thư mục cài BAMBOO Voice", SelectedPath = dirBox.Text })
                    if (d.ShowDialog(this) == DialogResult.OK) dirBox.Text = Path.Combine(d.SelectedPath, "OmniVoice");
            };
            desktopChk = new CheckBox { Text = "Tạo biểu tượng ngoài màn hình Desktop", Checked = true, AutoSize = true, Location = new Point(26, 90) };
            infoLbl = new Label
            {
                Location = new Point(26, 126), Size = new Size(588, 170), ForeColor = Muted,
                Text = "• Cần kết nối Internet ở lần cài đầu tiên: tải Python, PyTorch (GPU NVIDIA) và model giọng nói, tổng khoảng 8–10 GB.\n"
                     + "• Thời gian: 15–40 phút tùy tốc độ mạng. Có thể tiếp tục dùng máy trong lúc chờ.\n"
                     + "• Nên có card NVIDIA (từ 6 GB VRAM). Không có GPU vẫn chạy được bằng CPU nhưng chậm.\n"
                     + "• Nếu đã có bản cũ (OmniVoice Studio / BAMBOO Voice) trong thư mục này: giọng đã lưu, file đã tạo, thư viện và model được giữ nguyên, cài đặt sẽ rất nhanh.\n"
                     + "• Toàn bộ dữ liệu (thư viện, model, giọng, file tạo ra) nằm gọn trong thư mục cài. Nên chọn ổ D:/E: để không làm đầy ổ C."
            };
            installBtn = new Button { Text = "Cài đặt", Location = new Point(482, 320), Size = new Size(130, 38), BackColor = Primary, ForeColor = Color.White, FlatStyle = FlatStyle.Flat, Font = new Font("Segoe UI Semibold", 10.5f) };
            installBtn.FlatAppearance.BorderSize = 0;
            installBtn.Click += delegate { StartInstall(); };
            page1.Controls.AddRange(new Control[] { l1, dirBox, browseBtn, desktopChk, infoLbl, installBtn });
            Controls.Add(page1);

            // --- Trang 2: tien trinh ---
            page2 = new Panel { Location = new Point(0, 84), Size = new Size(640, 386), Visible = false };
            stepLbl = new Label { Text = "Đang chuẩn bị…", Font = new Font("Segoe UI Semibold", 10.5f), AutoSize = false, Size = new Size(590, 24), Location = new Point(24, 18) };
            bar = new ProgressBar { Location = new Point(26, 48), Size = new Size(586, 10), Maximum = 100 };
            logBox = new TextBox { Location = new Point(26, 70), Size = new Size(586, 248), Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, BackColor = Color.FromArgb(246, 247, 251), Font = new Font("Consolas", 8.5f), BorderStyle = BorderStyle.FixedSingle };
            openBtn = new Button { Text = "Mở BAMBOO Voice", Location = new Point(432, 330), Size = new Size(180, 38), BackColor = Primary, ForeColor = Color.White, FlatStyle = FlatStyle.Flat, Font = new Font("Segoe UI Semibold", 10.5f), Visible = false };
            openBtn.FlatAppearance.BorderSize = 0;
            openBtn.Click += delegate { LaunchApp(); Close(); };
            closeBtn = new Button { Text = "Đóng", Location = new Point(326, 330), Size = new Size(98, 38), Visible = false };
            closeBtn.Click += delegate { Close(); };
            page2.Controls.AddRange(new Control[] { stepLbl, bar, logBox, openBtn, closeBtn });
            Controls.Add(page2);

            FormClosing += delegate (object s, FormClosingEventArgs e)
            {
                if (running && MessageBox.Show(this, "Đang cài đặt. Dừng lại và thoát? (Có thể chạy lại bộ cài sau, phần đã tải được giữ lại.)", "BAMBOO Voice", MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes)
                    e.Cancel = true;
            };
        }

        // Uu tien o khac o C con trong nhieu (>= 25 GB) de khong lam day o he thong
        static string DefaultDir()
        {
            string home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "OmniVoice");
            if (File.Exists(Path.Combine(home, "models.ok"))) return home; // da cai truoc do -> cap nhat tai cho
            try
            {
                string sys = Path.GetPathRoot(Environment.SystemDirectory).ToUpperInvariant();
                DriveInfo best = null;
                foreach (DriveInfo d in DriveInfo.GetDrives())
                {
                    if (d.DriveType != DriveType.Fixed || !d.IsReady) continue;
                    if (d.Name.ToUpperInvariant() == sys) continue;
                    if (d.AvailableFreeSpace < 25L * 1024 * 1024 * 1024) continue;
                    if (best == null || d.AvailableFreeSpace > best.AvailableFreeSpace) best = d;
                }
                if (best != null) return Path.Combine(best.RootDirectory.FullName, "OmniVoice");
            }
            catch { }
            return home;
        }

        void Log(string s)
        {
            if (InvokeRequired) { BeginInvoke(new Action<string>(Log), s); return; }
            logBox.AppendText(s + Environment.NewLine);
            Match m = Regex.Match(s, @"==>\s*\[(\d)/(\d)\]\s*(.*)");
            if (m.Success)
            {
                int a = int.Parse(m.Groups[1].Value), b = int.Parse(m.Groups[2].Value);
                bar.Value = Math.Min(95, 5 + (a - 1) * 90 / b);
                stepLbl.Text = "Bước " + a + "/" + b + ": " + m.Groups[3].Value;
            }
        }

        void SetStep(string s, int pct)
        {
            if (InvokeRequired) { BeginInvoke(new Action<string, int>(SetStep), s, pct); return; }
            stepLbl.Text = s;
            if (pct >= 0) bar.Value = pct;
        }

        void StartInstall()
        {
            appDir = dirBox.Text.Trim().TrimEnd('\\');
            if (appDir.Length < 4) { MessageBox.Show(this, "Thư mục cài đặt không hợp lệ."); return; }
            if (appDir.Contains(" ") && !Directory.Exists(appDir))
            {
                if (MessageBox.Show(this, "Đường dẫn có dấu cách có thể gây lỗi với một số thư viện. Vẫn tiếp tục?", "BAMBOO Voice", MessageBoxButtons.YesNo) != DialogResult.Yes) return;
            }
            page1.Visible = false; page2.Visible = true;
            running = true;
            Thread t = new Thread(Work) { IsBackground = true };
            t.Start();
        }

        void Work()
        {
            bool ok = false;
            try
            {
                SetStep("Đang tắt BAMBOO Voice nếu đang chạy…", 2);
                foreach (Process p in Process.GetProcesses())
                {
                    try
                    {
                        string path = p.MainModule.FileName;
                        if (path.StartsWith(appDir + "\\", StringComparison.OrdinalIgnoreCase) && p.Id != Process.GetCurrentProcess().Id) p.Kill();
                    }
                    catch { }
                }
                Thread.Sleep(800);
                SetStep("Đang giải nén ứng dụng…", 4);
                Directory.CreateDirectory(appDir);
                using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
                using (ZipArchive z = new ZipArchive(s, ZipArchiveMode.Read))
                {
                    foreach (ZipArchiveEntry e in z.Entries)
                    {
                        string dest = Path.GetFullPath(Path.Combine(appDir, e.FullName));
                        if (!dest.StartsWith(appDir, StringComparison.OrdinalIgnoreCase)) continue;
                        if (e.FullName.EndsWith("/")) { Directory.CreateDirectory(dest); continue; }
                        Directory.CreateDirectory(Path.GetDirectoryName(dest));
                        e.ExtractToFile(dest, true);
                    }
                }
                Log("Đã giải nén ứng dụng vào " + appDir);

                ProcessStartInfo si = new ProcessStartInfo("powershell.exe",
                    "-NoProfile -ExecutionPolicy Bypass -File \"" + Path.Combine(appDir, "install.ps1") + "\" -AppDir \"" + appDir + "\" -NoPause"
                    + (desktopChk.Checked ? "" : " -NoDesktop"));
                si.UseShellExecute = false;
                si.CreateNoWindow = true;
                si.RedirectStandardOutput = true;
                si.RedirectStandardError = true;
                si.StandardOutputEncoding = Encoding.UTF8;
                si.StandardErrorEncoding = Encoding.UTF8;
                si.WorkingDirectory = appDir;
                Process pr = new Process { StartInfo = si };
                pr.OutputDataReceived += delegate (object o, DataReceivedEventArgs e) { if (e.Data != null) Log(e.Data); };
                pr.ErrorDataReceived += delegate (object o, DataReceivedEventArgs e) { if (e.Data != null) Log(e.Data); };
                pr.Start();
                pr.BeginOutputReadLine();
                pr.BeginErrorReadLine();
                pr.WaitForExit();
                ok = pr.ExitCode == 0;
                if (ok) RegisterUninstall();
            }
            catch (Exception ex) { Log("LỖI: " + ex.Message); }
            running = false;
            BeginInvoke(new Action(delegate
            {
                closeBtn.Visible = true;
                if (ok)
                {
                    bar.Value = 100;
                    stepLbl.Text = "Cài đặt xong! Mở BAMBOO Voice từ biểu tượng trên Desktop hoặc Start Menu.";
                    stepLbl.ForeColor = Color.FromArgb(15, 157, 107);
                    openBtn.Visible = true;
                    openBtn.Focus();
                }
                else
                {
                    stepLbl.Text = "Cài đặt chưa xong. Kiểm tra Internet rồi chạy lại bộ cài (phần đã tải được giữ lại).";
                    stepLbl.ForeColor = Color.FromArgb(214, 69, 69);
                }
            }));
        }

        void RegisterUninstall()
        {
            try
            {
                using (RegistryKey k = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\OmniVoiceStudio"))
                {
                    k.SetValue("DisplayName", "BAMBOO Voice");
                    k.SetValue("DisplayVersion", Program.Version);
                    k.SetValue("Publisher", "BAMBOO Voice");
                    k.SetValue("InstallLocation", appDir);
                    k.SetValue("DisplayIcon", Path.Combine(appDir, "BAMBOO Voice.exe"));
                    k.SetValue("UninstallString", "powershell.exe -NoProfile -ExecutionPolicy Bypass -File \"" + Path.Combine(appDir, "uninstall.ps1") + "\"");
                    k.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                    k.SetValue("EstimatedSize", 9000000, RegistryValueKind.DWord);
                }
            }
            catch (Exception ex) { Log("Không ghi được mục gỡ cài đặt: " + ex.Message); }
        }

        void LaunchApp()
        {
            try { Process.Start(new ProcessStartInfo(Path.Combine(appDir, "BAMBOO Voice.exe")) { WorkingDirectory = appDir }); }
            catch (Exception ex) { MessageBox.Show(this, ex.Message); }
        }
    }
}
