# Run in a fresh implementation directory after tools/vivado.tcl.
param(
    [Parameter(Mandatory=$true)][string]$VivadoHome,
    [string]$Design = "$PSScriptRoot/../example/design.json"
)
$ErrorActionPreference = 'Stop'
$vivadoTool = (Resolve-Path -LiteralPath $VivadoHome).Path
$reference = (Resolve-Path -LiteralPath $Design).Path
$netlist = (Resolve-Path -LiteralPath 'mapped.v').Path
$scratch = New-Item -ItemType Directory -Path ('functional-' + [guid]::NewGuid().ToString('N'))
Push-Location -LiteralPath $scratch.FullName
try {
    & python "$PSScriptRoot/signature.py" $reference
    if ($LASTEXITCODE -ne 0) { throw 'Reference failed' }
    & "$vivadoTool/bin/xvlog.bat" --sv "$PSScriptRoot/tb_signature.sv" *> bench.log
    if ($LASTEXITCODE -ne 0) { Get-Content bench.log -Tail 12; throw 'Testbench compilation failed' }
    & "$vivadoTool/bin/xvlog.bat" $netlist "$vivadoTool/data/verilog/src/glbl.v" *> design.log
    if ($LASTEXITCODE -ne 0) { Get-Content design.log -Tail 12; throw 'Netlist compilation failed' }
    & "$vivadoTool/bin/xelab.bat" --mt 3 -L unisims_ver -L unimacro_ver -L secureip work.tb_signature work.glbl -s check_fir *> link.log
    if ($LASTEXITCODE -ne 0) { Get-Content link.log -Tail 12; throw 'Elaboration failed' }
    & "$vivadoTool/bin/xsim.bat" check_fir -runall *> sim.log
    $exitCode = $LASTEXITCODE
    $mismatch = Select-String -Path sim.log -Pattern 'SIGNATURE_MISMATCH|^ERROR:|^FATAL:' -Quiet
    $passed = Select-String -Path sim.log -Pattern '^SIGNATURE_PASS cycles=100000$' -Quiet
    if ($exitCode -ne 0 -or $mismatch -or !$passed) {
        Get-Content sim.log -Tail 20
        throw 'Post-route signature mismatch'
    }
    Get-Content sim.log -Tail 12
} finally {
    Pop-Location
}
