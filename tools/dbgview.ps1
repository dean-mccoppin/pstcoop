# Capture OutputDebugString messages (where SDL_Log goes on Windows) from the game
# and append them to a file. Run in the background while testing:
#   powershell -File dbgview.ps1 <out.txt> [seconds]
# Only messages from Torment.exe processes are kept.
param([string]$Out, [int]$Seconds = 900)

Add-Type @"
using System;
using System.IO;
using System.Threading;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.IO.MemoryMappedFiles;
public static class DbWin {
  public static void Run(string outPath, int seconds) {
    bool created;
    var ready = new EventWaitHandle(false, EventResetMode.AutoReset, "DBWIN_BUFFER_READY", out created);
    var data = new EventWaitHandle(false, EventResetMode.AutoReset, "DBWIN_DATA_READY", out created);
    var mmf = MemoryMappedFile.CreateOrOpen("DBWIN_BUFFER", 4096);
    var view = mmf.CreateViewAccessor(0, 4096);
    var end = DateTime.Now.AddSeconds(seconds);
    using (var w = new StreamWriter(outPath, true)) {
      w.AutoFlush = true;
      w.WriteLine("--- capture started " + DateTime.Now.ToString("HH:mm:ss"));
      ready.Set();
      while (DateTime.Now < end) {
        if (!data.WaitOne(1000)) continue;
        int pid = view.ReadInt32(0);
        var bytes = new byte[4092];
        view.ReadArray(4, bytes, 0, bytes.Length);
        int n = Array.IndexOf(bytes, (byte)0); if (n < 0) n = bytes.Length;
        string msg = System.Text.Encoding.UTF8.GetString(bytes, 0, n).TrimEnd();
        string name = "";
        try { name = Process.GetProcessById(pid).ProcessName; } catch {}
        if (name == "Torment" || name == "TormentCoop") w.WriteLine(DateTime.Now.ToString("HH:mm:ss.fff") + " [" + pid + "] " + msg);
        ready.Set();
      }
    }
  }
}
"@
[DbWin]::Run($Out, $Seconds)
