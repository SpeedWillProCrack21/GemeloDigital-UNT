# Voz de respuesta del motor (la llama Voz.h) con la voz en espanol instalada en Windows; funciona sin Internet.
# Convierte el texto del archivo -Texto en el audio -Wav y entrega en que milisegundo suena cada visema.
param([string]$Texto, [string]$Wav)
$ErrorActionPreference = "Stop"
function Responder($linea) { [Console]::Out.WriteLine($linea) }

Add-Type -AssemblyName System.Speech
$voz = New-Object System.Speech.Synthesis.SpeechSynthesizer
$es = $voz.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like "es-*" } | Select-Object -First 1
if (-not $es) { Responder "ERROR|no hay una voz en espanol instalada"; exit 1 }
$voz.SelectVoice($es.VoiceInfo.Name)
$voz.Rate = 1
$voz.SetOutputToWaveFile($Wav)
$null = Register-ObjectEvent -InputObject $voz -EventName VisemeReached -SourceIdentifier visema
$voz.Speak([IO.File]::ReadAllText($Texto, [Text.Encoding]::UTF8))
$voz.Dispose()
$fin = 0
foreach ($e in Get-Event -SourceIdentifier visema -ErrorAction SilentlyContinue) {
    $a = $e.SourceEventArgs
    $ms = [int]$a.AudioPosition.TotalMilliseconds
    Responder ("VISEMA|{0}|{1}" -f $ms, $a.Viseme)
    $fin = [Math]::Max($fin, $ms + [int]$a.Duration.TotalMilliseconds)
}
Responder "DURACION|$fin"
exit 0
