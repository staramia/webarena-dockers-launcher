$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $ScriptDir

python "$RootDir/launcher/manage_webarena_core.py" status --config "$RootDir/configs/webarena_core.json" $args
