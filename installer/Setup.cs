using System;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

namespace PicKitSetup
{
    internal static class Installer
    {
        public const string AppName = "PicKit";
        public const string Version = "1.0";

        public static string DefaultDir
        {
            get
            {
                return Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    Path.Combine("Programs", AppName));
            }
        }

        public static void Install(string dir, bool desktopShortcut, Action<int, string> report)
        {
            dir = Path.GetFullPath(dir);
            if (report != null) report(0, "正在准备...");
            if (!Directory.Exists(dir)) Directory.CreateDirectory(dir);

            Assembly asm = Assembly.GetExecutingAssembly();
            using (Stream stream = asm.GetManifestResourceStream("payload.zip"))
            {
                if (stream == null) throw new InvalidOperationException("安装包数据损坏（payload.zip 缺失）");
                using (ZipArchive archive = new ZipArchive(stream, ZipArchiveMode.Read))
                {
                    int total = archive.Entries.Count;
                    int done = 0;
                    foreach (ZipArchiveEntry entry in archive.Entries)
                    {
                        string relative = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                        string target = Path.Combine(dir, relative);
                        if (entry.FullName.EndsWith("/"))
                        {
                            Directory.CreateDirectory(target);
                        }
                        else
                        {
                            string parent = Path.GetDirectoryName(target);
                            if (!string.IsNullOrEmpty(parent)) Directory.CreateDirectory(parent);
                            entry.ExtractToFile(target, true);
                        }
                        done++;
                        if (report != null && (done % 5 == 0 || done == total))
                        {
                            report((int)(done * 100L / Math.Max(1, total)),
                                   "正在安装 " + done.ToString() + " / " + total.ToString() + " 个文件");
                        }
                    }
                }
            }

            string exe = Path.Combine(dir, AppName + ".exe");
            if (report != null) report(100, "正在写入卸载信息...");
            try { WriteUninstall(dir); } catch (Exception) { }
            try { RegisterUninstall(dir, exe); } catch (Exception) { }

            if (report != null) report(100, "正在创建快捷方式...");
            try
            {
                string programs = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
                string startMenuDir = Path.Combine(programs, AppName);
                Directory.CreateDirectory(startMenuDir);
                MakeShortcut(Path.Combine(startMenuDir, AppName + ".lnk"), exe, dir);
            }
            catch (Exception) { }
            if (desktopShortcut)
            {
                try
                {
                    MakeShortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Desktop),
                                              AppName + ".lnk"), exe, dir);
                }
                catch (Exception) { }
            }
            if (report != null) report(100, "安装完成");
        }

        private static void MakeShortcut(string link, string target, string workdir)
        {
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType == null) return;
            object shell = Activator.CreateInstance(shellType);
            object shortcut = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null,
                                                     shell, new object[] { link });
            Type st = shortcut.GetType();
            st.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut, new object[] { target });
            st.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut, new object[] { workdir });
            st.InvokeMember("IconLocation", BindingFlags.SetProperty, null, shortcut, new object[] { target });
            st.InvokeMember("Description", BindingFlags.SetProperty, null, shortcut,
                            new object[] { "PicKit 图片批处理" });
            st.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
        }

        private static void WriteUninstall(string dir)
        {
            string bat = string.Join("\r\n", new string[]
            {
                "@echo off",
                "taskkill /f /im PicKit.exe >nul 2>&1",
                "del \"%USERPROFILE%\\Desktop\\PicKit.lnk\" >nul 2>&1",
                "del \"%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\PicKit\\PicKit.lnk\" >nul 2>&1",
                "rmdir \"%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\PicKit\" >nul 2>&1",
                "reg delete \"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\" /v PicKit /f >nul 2>&1",
                "reg delete \"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\PicKit\" /f >nul 2>&1",
                "rmdir /s /q \"%APPDATA%\\PicKit\" >nul 2>&1",
                "set \"PKDIR=%~dp0\"",
                "start \"\" powershell -NoProfile -WindowStyle Hidden -Command \"Start-Sleep -Seconds 2; $p = $env:PKDIR.TrimEnd('\\'); Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction SilentlyContinue\"",
                "exit",
                ""
            });
            File.WriteAllText(Path.Combine(dir, "uninstall.bat"), bat, System.Text.Encoding.Default);
        }

        private static void RegisterUninstall(string dir, string exe)
        {
            using (RegistryKey key = Registry.CurrentUser.CreateSubKey(
                "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + AppName))
            {
                key.SetValue("DisplayName", "PicKit 图片批处理");
                key.SetValue("DisplayVersion", Version);
                key.SetValue("Publisher", "PicKit");
                key.SetValue("InstallLocation", dir);
                key.SetValue("DisplayIcon", exe);
                key.SetValue("UninstallString", "\"" + Path.Combine(dir, "uninstall.bat") + "\"");
                key.SetValue("NoModify", 1, RegistryValueKind.DWord);
                key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                try
                {
                    long size = 0;
                    foreach (string f in Directory.GetFiles(dir, "*", SearchOption.AllDirectories))
                    {
                        size += new FileInfo(f).Length;
                    }
                    key.SetValue("EstimatedSize", (int)(size / 1024), RegistryValueKind.DWord);
                }
                catch (Exception) { }
            }
        }
    }

    internal sealed class SetupForm : Form
    {
        private readonly bool installDesktop;
        private readonly bool runAfter;
        private TextBox txtDir;
        private CheckBox chkDesktop;
        private CheckBox chkRun;
        private Button btnInstall;
        private Button btnBrowse;
        private Button btnCancel;
        private ProgressBar progress;
        private Label lblStatus;
        private bool busy;
        private EventHandler installHandler;

        public SetupForm(string defaultDir, bool desktop, bool run)
        {
            installDesktop = desktop;
            runAfter = run;
            Text = "PicKit 安装程序";
            ClientSize = new Size(620, 330);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.White;
            Font = new Font("Microsoft YaHei UI", 9F);
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch (Exception) { }
            BuildUi(defaultDir);
        }

        private void BuildUi(string defaultDir)
        {
            Panel banner = new Panel();
            banner.SetBounds(0, 0, 620, 76);
            banner.BackColor = Color.FromArgb(47, 111, 237);
            Controls.Add(banner);

            Label title = new Label();
            title.Text = "PicKit 安装程序";
            title.Font = new Font("Microsoft YaHei UI", 17F, FontStyle.Bold);
            title.ForeColor = Color.White;
            title.AutoSize = true;
            title.Location = new Point(22, 12);
            banner.Controls.Add(title);

            Label sub = new Label();
            sub.Text = "批量转格式 · 改尺寸 · 重命名 · 压缩";
            sub.Font = new Font("Microsoft YaHei UI", 9F);
            sub.ForeColor = Color.FromArgb(220, 232, 255);
            sub.AutoSize = true;
            sub.Location = new Point(25, 48);
            banner.Controls.Add(sub);

            Label lblWhere = new Label();
            lblWhere.Text = "安装位置";
            lblWhere.AutoSize = true;
            lblWhere.Location = new Point(24, 104);
            Controls.Add(lblWhere);

            txtDir = new TextBox();
            txtDir.SetBounds(100, 100, 396, 24);
            txtDir.Text = defaultDir;
            Controls.Add(txtDir);

            btnBrowse = new Button();
            btnBrowse.Text = "浏览...";
            btnBrowse.SetBounds(504, 99, 88, 26);
            btnBrowse.Click += delegate { BrowseFolder(); };
            Controls.Add(btnBrowse);

            Label lblHint = new Label();
            lblHint.Text = "建议保持默认位置；需要约 43 MB 磁盘空间。";
            lblHint.ForeColor = Color.FromArgb(120, 128, 140);
            lblHint.Font = new Font("Microsoft YaHei UI", 8F);
            lblHint.AutoSize = true;
            lblHint.Location = new Point(100, 128);
            Controls.Add(lblHint);

            chkDesktop = new CheckBox();
            chkDesktop.Text = "创建桌面快捷方式";
            chkDesktop.Checked = installDesktop;
            chkDesktop.SetBounds(100, 158, 300, 22);
            Controls.Add(chkDesktop);

            chkRun = new CheckBox();
            chkRun.Text = "安装完成后运行 PicKit";
            chkRun.Checked = runAfter;
            chkRun.SetBounds(100, 184, 300, 22);
            Controls.Add(chkRun);

            lblStatus = new Label();
            lblStatus.Text = "就绪";
            lblStatus.ForeColor = Color.FromArgb(110, 118, 130);
            lblStatus.AutoSize = true;
            lblStatus.Location = new Point(24, 222);
            Controls.Add(lblStatus);

            progress = new ProgressBar();
            progress.SetBounds(24, 244, 568, 10);
            progress.Minimum = 0;
            progress.Maximum = 100;
            Controls.Add(progress);

            btnInstall = new Button();
            btnInstall.Text = "安装";
            btnInstall.SetBounds(468, 272, 124, 38);
            btnInstall.BackColor = Color.FromArgb(47, 111, 237);
            btnInstall.ForeColor = Color.White;
            btnInstall.FlatStyle = FlatStyle.Flat;
            btnInstall.FlatAppearance.BorderSize = 0;
            btnInstall.Font = new Font("Microsoft YaHei UI", 10F, FontStyle.Bold);
            installHandler = delegate { StartInstall(); };
            btnInstall.Click += installHandler;
            Controls.Add(btnInstall);

            btnCancel = new Button();
            btnCancel.Text = "取消";
            btnCancel.SetBounds(360, 272, 96, 38);
            btnCancel.Click += delegate { Close(); };
            Controls.Add(btnCancel);

            AcceptButton = btnInstall;
            CancelButton = btnCancel;
        }

        private void BrowseFolder()
        {
            using (FolderBrowserDialog dialog = new FolderBrowserDialog())
            {
                dialog.Description = "选择 PicKit 的安装位置";
                dialog.SelectedPath = txtDir.Text;
                if (dialog.ShowDialog(this) == DialogResult.OK)
                {
                    txtDir.Text = dialog.SelectedPath;
                }
            }
        }

        private void StartInstall()
        {
            if (busy) return;
            string dir = txtDir.Text.Trim().Trim('"');
            if (dir.Length == 0)
            {
                MessageBox.Show(this, "请填写安装位置。", "PicKit", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            try
            {
                dir = Path.GetFullPath(dir);
            }
            catch (Exception)
            {
                MessageBox.Show(this, "安装路径不合法。", "PicKit", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            if (string.Equals(dir.TrimEnd('\\'), Path.GetPathRoot(dir).TrimEnd('\\'),
                              StringComparison.OrdinalIgnoreCase))
            {
                MessageBox.Show(this, "请不要直接安装到磁盘根目录，换一个文件夹。", "PicKit",
                                MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            busy = true;
            btnInstall.Enabled = false;
            btnBrowse.Enabled = false;
            txtDir.Enabled = false;
            chkDesktop.Enabled = false;
            chkRun.Enabled = false;
            btnCancel.Text = "关闭";
            lblStatus.Text = "正在安装...";

            bool desktop = chkDesktop.Checked;
            bool run = chkRun.Checked;
            Thread thread = new Thread(delegate()
            {
                try
                {
                    Installer.Install(dir, desktop, Report);
                    FinishOk(dir, run);
                }
                catch (Exception ex)
                {
                    FinishError(ex);
                }
            });
            thread.IsBackground = true;
            thread.Start();
        }

        private void Report(int percent, string text)
        {
            if (InvokeRequired)
            {
                BeginInvoke((MethodInvoker)delegate { Report(percent, text); });
                return;
            }
            progress.Value = Math.Max(0, Math.Min(100, percent));
            lblStatus.Text = text;
        }

        private void FinishOk(string dir, bool run)
        {
            if (InvokeRequired)
            {
                BeginInvoke((MethodInvoker)delegate { FinishOk(dir, run); });
                return;
            }
            progress.Value = 100;
            lblStatus.Text = "安装完成，可以开始使用。";
            btnInstall.Text = "完成";
            btnInstall.Enabled = true;
            if (installHandler != null) btnInstall.Click -= installHandler;
            btnInstall.Click += delegate { Close(); };
            btnCancel.Visible = false;
            busy = false;
            if (run)
            {
                try { System.Diagnostics.Process.Start(Path.Combine(dir, "PicKit.exe")); }
                catch (Exception) { }
            }
        }

        private void FinishError(Exception ex)
        {
            if (InvokeRequired)
            {
                BeginInvoke((MethodInvoker)delegate { FinishError(ex); });
                return;
            }
            busy = false;
            btnInstall.Enabled = true;
            btnBrowse.Enabled = true;
            txtDir.Enabled = true;
            chkDesktop.Enabled = true;
            chkRun.Enabled = true;
            lblStatus.Text = "安装失败。";
            MessageBox.Show(this,
                "安装失败：\r\n" + ex.Message + "\r\n\r\n如果目标目录在系统保护位置，请换到用户目录或使用管理员身份运行。",
                "PicKit", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }

    internal static class Program
    {
        [STAThread]
        private static void Main(string[] args)
        {
            bool silent = false;
            bool desktop = false;
            bool desktopSpecified = false;
            bool run = true;
            string dir = null;

            foreach (string raw in args)
            {
                string a = raw.Trim();
                if (a.Equals("/S", StringComparison.OrdinalIgnoreCase) ||
                    a.Equals("/SILENT", StringComparison.OrdinalIgnoreCase)) silent = true;
                else if (a.StartsWith("/DIR=", StringComparison.OrdinalIgnoreCase)) dir = a.Substring(5).Trim('"');
                else if (a.StartsWith("/D=", StringComparison.OrdinalIgnoreCase)) dir = a.Substring(3).Trim('"');
                else if (a.StartsWith("/DESKTOP=", StringComparison.OrdinalIgnoreCase))
                {
                    desktop = a.Substring(9) == "1";
                    desktopSpecified = true;
                }
                else if (a.Equals("/NORUN", StringComparison.OrdinalIgnoreCase)) run = false;
            }
            if (string.IsNullOrEmpty(dir)) dir = Installer.DefaultDir;
            if (!silent && !desktopSpecified) desktop = true;

            if (silent)
            {
                try
                {
                    Installer.Install(dir, desktop, null);
                    Environment.Exit(0);
                }
                catch (Exception ex)
                {
                    try
                    {
                        File.AppendAllText(Path.Combine(Path.GetTempPath(), "pickit-setup.log"),
                                           DateTime.Now.ToString() + "  " + ex.ToString() + Environment.NewLine);
                    }
                    catch (Exception) { }
                    Environment.Exit(1);
                }
            }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupForm(dir, desktop, run));
        }
    }
}
