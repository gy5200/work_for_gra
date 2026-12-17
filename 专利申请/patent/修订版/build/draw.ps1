param([string]$Spec, [string]$OutDir)
# Draw the figures described by $Spec (JSON produced by figures.js) with System.Drawing.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$doc = [System.IO.File]::ReadAllText($Spec, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
$fontName = [string]$doc.font
$black = [System.Drawing.Brushes]::Black
$white = [System.Drawing.Brushes]::White
$script:fonts = @{}
function Get-Font([single]$size, [bool]$bold) {
  $k = ([string][int]$size) + $(if ($bold) { 'b' } else { '' })
  if (-not $script:fonts.ContainsKey($k)) {
    $style = if ($bold) { [System.Drawing.FontStyle]::Bold } else { [System.Drawing.FontStyle]::Regular }
    $script:fonts[$k] = New-Object System.Drawing.Font($fontName, $size, $style, [System.Drawing.GraphicsUnit]::Pixel)
  }
  return $script:fonts[$k]
}
function To-Points($arr) {
  $pts = New-Object 'System.Drawing.PointF[]' $arr.Count
  for ($i = 0; $i -lt $arr.Count; $i++) { $pts[$i] = New-Object System.Drawing.PointF([single]$arr[$i][0], [single]$arr[$i][1]) }
  return ,$pts
}
foreach ($fig in $doc.figures) {
  $bmp = New-Object System.Drawing.Bitmap([int]$fig.width, [int]$fig.height)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.Clear([System.Drawing.Color]::White)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
  foreach ($o in $fig.ops) {
    $pen = New-Object System.Drawing.Pen([System.Drawing.Color]::Black, [single]$(if ($o.thin) { 2.5 } else { 4 }))
    if ($o.dash) { $pen.DashStyle = [System.Drawing.Drawing2D.DashStyle]::Dash }
    switch ([string]$o.op) {
      'fill' { $g.FillRectangle($white, [single]$o.x, [single]$o.y, [single]$o.w, [single]$o.h) }
      'rect' {
        if ($o.fill -eq 'white') { $g.FillRectangle($white, [single]$o.x, [single]$o.y, [single]$o.w, [single]$o.h) }
        if ($o.fill -eq 'black') { $g.FillRectangle($black, [single]$o.x, [single]$o.y, [single]$o.w, [single]$o.h) }
        $g.DrawRectangle($pen, [single]$o.x, [single]$o.y, [single]$o.w, [single]$o.h)
      }
      'ellipse' {
        $g.FillEllipse($white, [single]$o.x, [single]$o.y, [single]$o.w, [single]$o.h)
        $g.DrawEllipse($pen, [single]$o.x, [single]$o.y, [single]$o.w, [single]$o.h)
      }
      'poly' {
        $pts = To-Points $o.pts
        if ($o.closed) { $g.FillPolygon($white, $pts); $g.DrawPolygon($pen, $pts) } else { $g.DrawLines($pen, $pts) }
      }
      'line' { $pts = To-Points $o.pts; $g.DrawLines($pen, $pts) }
      'arrow' {
        $pts = To-Points $o.pts
        $n = $pts.Length
        if ($n -ge 2) {
          $tip = $pts[$n - 1]; $prev = $pts[$n - 2]
          $dx = $tip.X - $prev.X; $dy = $tip.Y - $prev.Y; $len = [Math]::Sqrt($dx * $dx + $dy * $dy)
          if ($len -gt 1) {
            $ux = $dx / $len; $uy = $dy / $len
            $L = [single]26; $Wd = [single]20
            if ($len -lt $L) { $L = [single]$len }
            $bx = $tip.X - $ux * $L; $by = $tip.Y - $uy * $L
            $base = New-Object System.Drawing.PointF([single]$bx, [single]$by)
            $head = New-Object 'System.Drawing.PointF[]' 3
            $head[0] = $tip
            $head[1] = New-Object System.Drawing.PointF([single]($bx - $uy * $Wd / 2), [single]($by + $ux * $Wd / 2))
            $head[2] = New-Object System.Drawing.PointF([single]($bx + $uy * $Wd / 2), [single]($by - $ux * $Wd / 2))
            if ($n -eq 2) { $g.DrawLine($pen, $pts[0], $base) }
            else {
              $body = New-Object 'System.Drawing.PointF[]' $n
              for ($i = 0; $i -lt ($n - 1); $i++) { $body[$i] = $pts[$i] }
              $body[$n - 1] = $base
              $g.DrawLines($pen, $body)
            }
            $g.FillPolygon($black, $head)
          }
        }
      }
      'text' {
        $f = Get-Font ([single]$o.size) ([bool]$o.bold)
        $sf = New-Object System.Drawing.StringFormat
        $sf.Alignment = switch ([string]$o.align) { 'l' { [System.Drawing.StringAlignment]::Near } 'r' { [System.Drawing.StringAlignment]::Far } default { [System.Drawing.StringAlignment]::Center } }
        $sf.LineAlignment = [System.Drawing.StringAlignment]::Center
        $rect = New-Object System.Drawing.RectangleF([single]$o.x, [single]$o.y, [single]$o.w, [single]$o.h)
        $g.DrawString([string]$o.text, $f, $black, $rect, $sf)
      }
    }
    $pen.Dispose()
  }
  $g.Flush()
  $g.Dispose()                                   # 必须先释放 Graphics，再保存位图，否则 GDI+ 报通用错误
  $out = Join-Path $OutDir ([string]$fig.key + '.png')
  $bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
  $bmp.Dispose()
  Write-Output ('OK ' + $fig.key)
}
