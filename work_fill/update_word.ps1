param([string]$DocPath, [string]$PdfPath)
$ErrorActionPreference = "Stop"
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($DocPath)
    # Update all fields (SEQ/STYLEREF captions), then TOC entries, then page numbers.
    $doc.Fields.Update() | Out-Null
    foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
    foreach ($tof in $doc.TablesOfFigures) { $tof.Update() }
    $doc.Fields.Update() | Out-Null
    foreach ($toc in $doc.TablesOfContents) { $toc.UpdatePageNumbers() }
    $doc.Repaginate()
    $doc.Save()
    $doc.ExportAsFixedFormat($PdfPath, 17)  # wdExportFormatPDF
    Write-Output ("pages: " + $doc.ComputeStatistics(2))  # wdStatisticPages
    $doc.Close(0)
} finally {
    $word.Quit()
    [System.Runtime.Interopservices.Marshal]::ReleaseComObject($word) | Out-Null
}
Write-Output "done"
