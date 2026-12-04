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
$menu = [Windows.Forms.MenuStrip]::new()
$fileMenu = [Windows.Forms.ToolStripMenuItem]::new('File')
$editMenu = [Windows.Forms.ToolStripMenuItem]::new('Edit')
$moreMenu = [Windows.Forms.ToolStripMenuItem]::new('More')
[void]$moreMenu.DropDownItems.Add('Nested fixture command')
[void]$fileMenu.DropDownItems.Add('Open fixture')
[void]$fileMenu.DropDownItems.Add($moreMenu)
[void]$editMenu.DropDownItems.Add('Copy fixture')
[void]$menu.Items.Add($fileMenu)
[void]$menu.Items.Add($editMenu)
$form.MainMenuStrip = $menu
$form.Controls.Add($menu)
$button = [Windows.Forms.Button]::new()
$button.Text = 'Capture fixture button'
$button.AccessibleName = 'Capture fixture button'
$button.Location = [Drawing.Point]::new(24, 70)
$button.Size = [Drawing.Size]::new(180, 40)
$form.Controls.Add($button)
$edit = [Windows.Forms.TextBox]::new()
$edit.AccessibleName = 'Capture fixture input'
$edit.Text = 'Fixture text'
$edit.Location = [Drawing.Point]::new(24, 125)
$edit.Width = 180
$form.Controls.Add($edit)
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
