$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class FixtureFocus {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
}
'@
$form = [Windows.Forms.Form]::new()
$form.Text = 'Central CI Foreground Screenshot Fixture'
$form.ClientSize = [Drawing.Size]::new(640, 400)
$form.StartPosition = 'CenterScreen'
$form.BackColor = [Drawing.Color]::FromArgb(20, 170, 200)
$form.TopMost = $true
$timer = [Windows.Forms.Timer]::new()
$timer.Interval = 200
$ready = Join-Path $env:RUNNER_TEMP 'foreground-fixture.ready'
$timer.Add_Tick({
    if ([FixtureFocus]::GetForegroundWindow() -eq $form.Handle) {
        [IO.File]::WriteAllText($ready, $form.Handle.ToInt64().ToString())
        $timer.Stop()
    } else { $form.Activate() }
})
$form.Add_Shown({ $form.Activate(); $timer.Start() })
try { [Windows.Forms.Application]::Run($form) }
finally { $timer.Dispose(); $form.Dispose() }
