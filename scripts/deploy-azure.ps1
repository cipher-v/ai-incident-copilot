param(
    [Parameter(Mandatory = $true)]
    [string]$ResourceGroup,

    [Parameter(Mandatory = $true)]
    [string]$Location,

    [Parameter(Mandatory = $true)]
    [string]$ContainerAppEnvironment,

    [Parameter(Mandatory = $true)]
    [string]$BackendAppName,

    [Parameter(Mandatory = $true)]
    [string]$FrontendAppName,

    [Parameter(Mandatory = $true)]
    [string]$PostgresServerName,

    [Parameter(Mandatory = $true)]
    [string]$PostgresAdminUser,

    [Parameter(Mandatory = $true)]
    [SecureString]$PostgresAdminPassword,

    [string]$SubscriptionId,
    [string]$OpenAIApiKey,
    [string]$OpenAIModel = "gpt-4o-mini",
    [string]$AzureOpenAIEndpoint,
    [string]$AzureOpenAIApiKey,
    [string]$AzureOpenAIApiVersion = "2024-10-21",
    [string]$AzureOpenAIDeployment
)

$ErrorActionPreference = "Stop"

function Require-Command {
    param([string]$Name)

    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command '$Name' is not installed or not on PATH."
    }
}

function Run-Az {
    param(
        [Parameter(ValueFromRemainingArguments = $true)]
        [string[]]$Arguments
    )

    Write-Host ">> az $($Arguments -join ' ')"
    & az @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Azure CLI command failed: az $($Arguments -join ' ')"
    }
}

function Get-AzValue {
    param(
        [Parameter(ValueFromRemainingArguments = $true)]
        [string[]]$Arguments
    )

    $result = & az @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Azure CLI command failed: az $($Arguments -join ' ')"
    }

    return ($result | Out-String).Trim()
}

Require-Command az

$repoRoot = Split-Path -Parent $PSScriptRoot
$backendSource = Join-Path $repoRoot "backend"
$frontendSource = Join-Path $repoRoot "frontend"
$plainPostgresPassword = [System.Net.NetworkCredential]::new("", $PostgresAdminPassword).Password
$encodedPostgresUser = [System.Uri]::EscapeDataString($PostgresAdminUser)
$encodedPostgresPassword = [System.Uri]::EscapeDataString($plainPostgresPassword)
$databaseHost = "${PostgresServerName}.postgres.database.azure.com"
$databaseUrl = "postgresql+psycopg://${encodedPostgresUser}:${encodedPostgresPassword}@${databaseHost}:5432/incident_copilot?sslmode=require"

if ($SubscriptionId) {
    Run-Az account set --subscription $SubscriptionId
}

Run-Az extension add --name containerapp --upgrade --allow-preview true
Run-Az provider register --namespace Microsoft.App
Run-Az provider register --namespace Microsoft.OperationalInsights
Run-Az provider register --namespace Microsoft.DBforPostgreSQL
Run-Az group create --name $ResourceGroup --location $Location

$environmentExists = $true
try {
    $null = Get-AzValue containerapp env show --name $ContainerAppEnvironment --resource-group $ResourceGroup --query id -o tsv 2>$null
} catch {
    $environmentExists = $false
}

if (-not $environmentExists) {
    Run-Az containerapp env create --name $ContainerAppEnvironment --resource-group $ResourceGroup --location $Location
}

$dbAdminLogin = "$PostgresAdminUser"

$serverExists = $true
try {
    $null = Get-AzValue postgres flexible-server show --name $PostgresServerName --resource-group $ResourceGroup --query name -o tsv 2>$null
} catch {
    $serverExists = $false
}

if (-not $serverExists) {
    Run-Az postgres flexible-server create `
        --resource-group $ResourceGroup `
        --name $PostgresServerName `
        --location $Location `
        --admin-user $dbAdminLogin `
        --admin-password $plainPostgresPassword `
        --sku-name Standard_B1ms `
        --tier Burstable `
        --version 16 `
        --public-access 0.0.0.0
}

$databaseExists = $true
try {
    $null = Get-AzValue postgres flexible-server db show --resource-group $ResourceGroup --server-name $PostgresServerName --database-name incident_copilot --query name -o tsv 2>$null
} catch {
    $databaseExists = $false
}

if (-not $databaseExists) {
    Run-Az postgres flexible-server db create --resource-group $ResourceGroup --server-name $PostgresServerName --database-name incident_copilot
}

$firewallRuleExists = $true
try {
    $null = Get-AzValue postgres flexible-server firewall-rule show --resource-group $ResourceGroup --name $PostgresServerName --rule-name AllowAzureServices --query name -o tsv 2>$null
} catch {
    $firewallRuleExists = $false
}

if (-not $firewallRuleExists) {
    Run-Az postgres flexible-server firewall-rule create --resource-group $ResourceGroup --name $PostgresServerName --rule-name AllowAzureServices --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0
}

Run-Az containerapp up `
    --name $BackendAppName `
    --resource-group $ResourceGroup `
    --location $Location `
    --environment $ContainerAppEnvironment `
    --source $backendSource `
    --ingress external `
    --target-port 8000

Run-Az containerapp secret set --name $BackendAppName --resource-group $ResourceGroup --secrets "database-url=$databaseUrl"

$backendEnvVars = @(
    "APP_VERSION=0.2.0",
    "DATABASE_URL=secretref:database-url",
    "ENABLE_VECTOR_RETRIEVAL=false",
    "LLM_PROVIDER=mock",
    "CORS_ORIGINS=*"
)

if ($OpenAIApiKey) {
    Run-Az containerapp secret set --name $BackendAppName --resource-group $ResourceGroup --secrets "openai-api-key=$OpenAIApiKey"
    $backendEnvVars += "LLM_PROVIDER=openai"
    $backendEnvVars += "OPENAI_API_KEY=secretref:openai-api-key"
    $backendEnvVars += "OPENAI_MODEL=$OpenAIModel"
} elseif ($AzureOpenAIEndpoint -and $AzureOpenAIApiKey -and $AzureOpenAIDeployment) {
    Run-Az containerapp secret set --name $BackendAppName --resource-group $ResourceGroup --secrets "azure-openai-api-key=$AzureOpenAIApiKey"
    $backendEnvVars += "LLM_PROVIDER=azure_openai"
    $backendEnvVars += "AZURE_OPENAI_ENDPOINT=$AzureOpenAIEndpoint"
    $backendEnvVars += "AZURE_OPENAI_API_KEY=secretref:azure-openai-api-key"
    $backendEnvVars += "AZURE_OPENAI_API_VERSION=$AzureOpenAIApiVersion"
    $backendEnvVars += "AZURE_OPENAI_DEPLOYMENT=$AzureOpenAIDeployment"
}

Run-Az containerapp update --name $BackendAppName --resource-group $ResourceGroup --set-env-vars @backendEnvVars

$backendFqdn = Get-AzValue containerapp show --name $BackendAppName --resource-group $ResourceGroup --query properties.configuration.ingress.fqdn -o tsv
$backendUrl = "https://$backendFqdn"

Run-Az containerapp up `
    --name $FrontendAppName `
    --resource-group $ResourceGroup `
    --location $Location `
    --environment $ContainerAppEnvironment `
    --source $frontendSource `
    --ingress external `
    --target-port 80

Run-Az containerapp update --name $FrontendAppName --resource-group $ResourceGroup --set-env-vars "VITE_API_BASE_URL=$backendUrl"

$frontendFqdn = Get-AzValue containerapp show --name $FrontendAppName --resource-group $ResourceGroup --query properties.configuration.ingress.fqdn -o tsv
$frontendUrl = "https://$frontendFqdn"

Run-Az containerapp update --name $BackendAppName --resource-group $ResourceGroup --set-env-vars "APP_VERSION=0.2.0" "DATABASE_URL=secretref:database-url" "ENABLE_VECTOR_RETRIEVAL=false" "LLM_PROVIDER=mock" "CORS_ORIGINS=$frontendUrl"

if ($OpenAIApiKey) {
    Run-Az containerapp update --name $BackendAppName --resource-group $ResourceGroup --set-env-vars "LLM_PROVIDER=openai" "OPENAI_API_KEY=secretref:openai-api-key" "OPENAI_MODEL=$OpenAIModel" "CORS_ORIGINS=$frontendUrl"
} elseif ($AzureOpenAIEndpoint -and $AzureOpenAIApiKey -and $AzureOpenAIDeployment) {
    Run-Az containerapp update --name $BackendAppName --resource-group $ResourceGroup --set-env-vars "LLM_PROVIDER=azure_openai" "AZURE_OPENAI_ENDPOINT=$AzureOpenAIEndpoint" "AZURE_OPENAI_API_KEY=secretref:azure-openai-api-key" "AZURE_OPENAI_API_VERSION=$AzureOpenAIApiVersion" "AZURE_OPENAI_DEPLOYMENT=$AzureOpenAIDeployment" "CORS_ORIGINS=$frontendUrl"
}

Write-Host ""
Write-Host "Deployment complete."
Write-Host "Frontend URL: $frontendUrl"
Write-Host "Backend URL:  $backendUrl"
Write-Host "Database host: $databaseHost"
