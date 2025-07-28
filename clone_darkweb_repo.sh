#!/bin/bash

# Set a base directory for cloned repositories
BASE_DIR="darkweb_scrapers"
mkdir -p "$BASE_DIR"
cd "$BASE_DIR"

# Define an array of all repository URLs
REPOS=(
  "https://github.com/apurvsinghgautam/robin"
  "https://github.com/DedSecInside/TorBoT"
  "https://github.com/danieleperera/OnionIngestor"
  "https://github.com/andreyglauzer/VigilantOnion"
  "https://github.com/josh0xA/darkdump"
  "https://github.com/iudicium/pryingdeep"
  "https://github.com/MikeMeliz/TorCrawl.py"
  "https://github.com/s-rah/onionscan"
  "https://github.com/ThreatCrawl/ThreatCrawl"
  "https://github.com/JarryShaw/darc"
  "https://github.com/megadose/OnionSearch"
  "https://github.com/RicYaben/midnight_sea"
  "https://github.com/GDGVIT/onion-crawler"
  "https://github.com/k4m4/onioff"
  "https://github.com/milesrichardson/docker-onion-nmap"
  "https://github.com/fdciabdul/darkus"
  "https://github.com/aledcuevas/dread-scraper"
  "https://github.com/octokami/darknet_forum"
  "https://github.com/ht-weng/darknet-market-scraper"
  "https://github.com/joelhagvall/tor-onion-site-scraper"
  "https://github.com/AdilKhan000/Darkweb_Scraper"
  "https://github.com/harshit089/Dark-Web-Scraper"
  "https://github.com/Myboi00/Darkweb-data-Crawler"
  "https://github.com/cibr-qcri/dizzy-datasets"
  "https://github.com/zilbers/dark-web-scraper"
)

# Loop through and clone each repository
for repo in "${REPOS[@]}"; do
  echo "Cloning $repo ..."
  git clone --depth=1 "$repo"
done

echo "✅ All repositories cloned into $BASE_DIR"
