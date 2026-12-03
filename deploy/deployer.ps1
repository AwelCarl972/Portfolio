# Mise en ligne : image, fichiers de données (data/raw) envoyés depuis le poste, redémarrage, vérification des pages.
# Lancé depuis la racine du dépôt, après docker build. Par défaut : les données des pages BTP, Martinique et
# La Réunion – Martinique. Exemple : .\deploy\deployer.ps1 -Fichiers decp_arrete2019,decp_arrete2022 -Pages /btp
# L'adresse du serveur n'est pas versionnée : elle se lit dans la variable d'environnement PORTFOLIO_HOTE
# (ex. utilisateur@adresse), à définir une fois sur le poste de déploiement.
param(
  [string[]]$Fichiers = @("decp_arrete2019", "decp_arrete2022", "sirene_decp",
                          "dvf_972", "dvf_974", "communes_972", "communes_974", "loyers_iles",
                          "decp_arrete2019_972", "decp_arrete2022_972", "sirene_decp_972",
                          "edf_horaire_972", "edf_annuel_972", "edf_co2_972", "edf_conso_972"),
  [string[]]$Pages = @("/", "/portfolio", "/energie", "/btp", "/martinique", "/martinique/electricite", "/reunion-martinique", "/observatoire", "/cv")
)
# Pas "Stop" : sous PowerShell 5.1, dès que la sortie est redirigée, ce que ssh écrit sur stderr (« Connection closed »)
# devient une erreur qui arrête le script. Chaque commande externe est vérifiée par son code de sortie ($LASTEXITCODE).
$ErrorActionPreference = "Continue"
$hote = $env:PORTFOLIO_HOTE
if (-not $hote) { throw "Définissez PORTFOLIO_HOTE (utilisateur@adresse du serveur) avant de lancer le déploiement." }
$tag = git rev-parse --short HEAD
$tmp = Join-Path $env:TEMP "portfolio-deploy"
New-Item -ItemType Directory -Force $tmp | Out-Null

Write-Host "1/4 Image $tag -> archive (docker save)"
docker save -o "$tmp\image.tar" "portfolio/web:$tag" portfolio/web:latest
if ($LASTEXITCODE) { throw "docker save a échoué" }

Write-Host "2/4 Envoi de l'image et des données"
tar czf "$tmp\donnees.tgz" -C data/raw ($Fichiers | ForEach-Object { "$_.csv" })
if ($LASTEXITCODE) { throw "tar a échoué (fichier absent de data/raw ?)" }
scp "$tmp\image.tar" "$tmp\donnees.tgz" "${hote}:/tmp/"
if ($LASTEXITCODE) { throw "scp a échoué" }

Write-Host "3/4 Chargement de l'image et des données sur le serveur"
ssh -t $hote "sudo docker load -i /tmp/image.tar && cd /srv/portfolio && sudo docker compose up -d && sudo docker compose cp /tmp/donnees.tgz portfolio-web:/app/data/ && sudo docker compose exec -T portfolio-web sh -c 'mkdir -p data/raw && tar xzf data/donnees.tgz -C data/raw && rm data/donnees.tgz' && sudo docker compose restart portfolio-web && rm /tmp/image.tar /tmp/donnees.tgz"
if ($LASTEXITCODE) { throw "le déploiement sur le serveur a échoué" }

Write-Host "4/4 Vérification"
# Le serveur calcule ses pages avant d'accepter des visiteurs : on attend qu'il réponde (2 min au plus)
$pret = $false
for ($i = 0; $i -lt 40 -and -not $pret; $i++) {
  Start-Sleep -Seconds 3
  try { $pret = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 https://axelclaude.fr/sante).StatusCode -eq 200 } catch { }
}
if (-not $pret) { throw "le site ne répond pas après 2 minutes" }
foreach ($p in $Pages) { "{0}  {1}" -f (Invoke-WebRequest -UseBasicParsing "https://axelclaude.fr$p").StatusCode, $p }
Remove-Item -Recurse -Force $tmp
