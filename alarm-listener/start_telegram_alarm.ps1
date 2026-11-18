$ErrorActionPreference = "Stop"
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$program = Join-Path $PSScriptRoot "live_alarm.py"
$reference = Join-Path $PSScriptRoot "alarm_reference.wav"

if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $reference)) {
    throw "Python environment or the saved alarm reference is missing."
}

Write-Host "Open your Telegram bot, press Start, and send it a message before continuing."
Read-Host "Copy the complete bot token, then press Enter to read it from the clipboard" | Out-Null
$env:TELEGRAM_BOT_TOKEN = (Get-Clipboard -Raw).Trim()
if ($env:TELEGRAM_BOT_TOKEN -notmatch '^\d+:[A-Za-z0-9_-]+$') {
    Remove-Item Env:TELEGRAM_BOT_TOKEN -ErrorAction SilentlyContinue
    throw "The clipboard does not contain a complete Telegram bot token. Copy the token from BotFather and try again."
}

try {
    Write-Host "Looking up chats that have sent a message to your bot..."
    & $python -B $program telegram-chats
    if ($LASTEXITCODE -ne 0) { throw "Could not retrieve Telegram chats." }
    $env:TELEGRAM_CHAT_ID = (Read-Host "Enter the chat ID shown above").Trim()
    Write-Host "Sending a test message..."
    & $python -B $program test-telegram
    if ($LASTEXITCODE -ne 0) { throw "Telegram test failed. Check the bot token and chat ID." }
    Write-Host "Starting the alarm listener. Press Ctrl+C to stop."
    & $python -B $program listen --reference $reference --notification telegram
} finally {
    Remove-Item Env:TELEGRAM_BOT_TOKEN, Env:TELEGRAM_CHAT_ID -ErrorAction SilentlyContinue
}
