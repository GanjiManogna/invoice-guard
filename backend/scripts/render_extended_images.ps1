param([Parameter(Mandatory)][string]$SpecPath, [Parameter(Mandatory)][string]$OutputPath)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$spec = Get-Content -LiteralPath $SpecPath -Raw | ConvertFrom-Json
$bitmap = [System.Drawing.Bitmap]::new(1100, 900)
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.Clear([System.Drawing.Color]::WhiteSmoke)
$graphics.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAlias
$fontName = if ($spec.mode -eq 'handwritten') { 'Segoe Print' } else { 'Arial' }
$font = [System.Drawing.Font]::new($fontName, 23)
$ink = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(32, 48, 78))
try {
    for ($i = 0; $i -lt $spec.lines.Count; $i++) {
        $graphics.DrawString([string]$spec.lines[$i], $font, $ink, [single](45 + ($i % 3) * 5), [single](35 + $i * 53))
    }
    if ($spec.mode -eq 'blurred') {
        foreach ($i in @(2, 12)) {
            $rect = [System.Drawing.Rectangle]::new(35, (30 + $i * 53), 990, 50)
            $crop = $bitmap.Clone($rect, $bitmap.PixelFormat)
            $small = [System.Drawing.Bitmap]::new($crop, 20, 2)
            $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBilinear
            $graphics.DrawImage($small, $rect)
            $small.Dispose(); $crop.Dispose()
        }
    }
    $bitmap.Save($OutputPath, [System.Drawing.Imaging.ImageFormat]::Png)
} finally {
    $ink.Dispose(); $font.Dispose(); $graphics.Dispose(); $bitmap.Dispose()
}
