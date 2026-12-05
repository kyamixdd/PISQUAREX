using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;

internal static class SetupBootstrap
{
    private static int Main(string[] args)
    {
        string workRoot = Path.Combine(Path.GetTempPath(), "PI2X-Setup-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(workRoot);
        try
        {
            string zipPath = Path.Combine(workRoot, "project.zip");
            string scriptPath = Path.Combine(workRoot, "setup_windows.ps1");
            string projectPath = Path.Combine(workRoot, "project");
            ExtractResource("PI2XSetup.ProjectZip", zipPath);
            ExtractResource("PI2XSetup.SetupScript", scriptPath);

            string command = "$ErrorActionPreference='Stop'; " +
                "Expand-Archive -LiteralPath '" + EscapePowerShell(zipPath) +
                "' -DestinationPath '" + EscapePowerShell(projectPath) + "' -Force; " +
                "& '" + EscapePowerShell(scriptPath) + "' -ProjectRoot '" +
                EscapePowerShell(projectPath) + "'";
            if (Array.IndexOf(args, "--validate") >= 0)
                command += " -ValidateOnly -NonInteractive";
            if (Array.IndexOf(args, "--noninteractive") >= 0)
                command += " -NonInteractive";

            string powershell = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.Windows),
                "System32\\WindowsPowerShell\\v1.0\\powershell.exe");
            ProcessStartInfo start = new ProcessStartInfo();
            start.FileName = powershell;
            start.Arguments = "-NoLogo -NoProfile -ExecutionPolicy Bypass -Command " + QuoteArgument(command);
            start.WorkingDirectory = workRoot;
            start.UseShellExecute = false;
            start.CreateNoWindow = false;
            Process process = Process.Start(start);
            if (process == null) throw new InvalidOperationException("Could not start Windows PowerShell.");
            process.WaitForExit();
            int result = process.ExitCode;
            process.Close();
            if (result == 0) Directory.Delete(workRoot, true);
            else Console.Error.WriteLine("Setup failed. Temporary files retained at: " + workRoot);
            return result;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine("PI2X setup bootstrap failed: " + error.Message);
            Console.Error.WriteLine("Temporary files: " + workRoot);
            return 1;
        }
    }

    private static void ExtractResource(string resourceName, string destination)
    {
        using (Stream source = Assembly.GetExecutingAssembly().GetManifestResourceStream(resourceName))
        {
            if (source == null) throw new FileNotFoundException("Embedded setup payload is missing: " + resourceName);
            using (FileStream output = File.Create(destination)) source.CopyTo(output);
        }
    }

    private static string EscapePowerShell(string value)
    {
        return value.Replace("'", "''");
    }

    private static string QuoteArgument(string value)
    {
        return "\"" + value.Replace("\"", "\\\"") + "\"";
    }
}