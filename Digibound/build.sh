#!/usr/bin/env bash
# Builds the Digibound debug APK on Ubuntu 22.04 or WSL. Needs internet and about 10 GB of free space.
set -e
sudo apt update
sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf libtool pkg-config zlib1g-dev \
    libncurses5-dev libncursesw5-dev libtinfo5 cmake libffi-dev libssl-dev
pip3 install --user --upgrade buildozer "cython<3"
export PATH="$HOME/.local/bin:$PATH"
buildozer -v android debug
echo "Done. The APK is in the bin folder."
