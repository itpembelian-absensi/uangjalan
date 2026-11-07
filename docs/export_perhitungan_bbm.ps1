$ErrorActionPreference = "Stop"
$html = Join-Path $PSScriptRoot "Perhitungan_BBM_dan_Uang_Jalan.html"
$docx = Join-Path $PSScriptRoot "Perhitungan_BBM_dan_Uang_Jalan.docx"
$pdf  = Join-Path $PSScriptRoot "Perhitungan_BBM_dan_Uang_Jalan.pdf"

if (-not (Test-Path $html)) { throw "HTML not found: $html" }

$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0

try {
  $doc = $word.Documents.Open([string]$html, $false, $true)
  # 16 = wdFormatXMLDocument (.docx)
  $docxPath = [string]$docx
  $pdfPath = [string]$pdf
  $fmtDocx = 16
  $fmtPdf = 17
  $doc.SaveAs2($docxPath, $fmtDocx)
  $doc.ExportAsFixedFormat($pdfPath, $fmtPdf)
  $falseRef = $false
  $doc.Close($falseRef)
  Write-Output "OK"
  Write-Output $docx
  Write-Output $pdf
}
finally {
  $word.Quit()
  [System.Runtime.Interopservices.Marshal]::ReleaseComObject($word) | Out-Null
}
