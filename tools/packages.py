#!/usr/bin/env python3
"""Writes the Homebrew formula (blood-mailtrap.rb) and the Scoop manifest (blood-mailtrap.json) for a release.

  python3 tools/packages.py VERSION SHA256SUMS.txt FOLDER
"""
import json, sys

version, sums, folder = sys.argv[1:4]
hashes = {name: hash for hash, name in (line.split() for line in open(sums))}
home = "https://github.com/benallfree/blood-mailtrap"
about = "Mail server for development that shows caught mail on a web page"


def file(platform): return f"{home}/releases/download/v{version}/{platform}", hashes[platform]


def choice(platform, indent="      "):
    url, hash = file(f"blood-mailtrap-{platform}.tar.gz")
    return f'{indent}url "{url}"\n{indent}sha256 "{hash}"\n'


formula = f'''class BloodMailtrap < Formula
  desc "{about}"
  homepage "{home}"
  version "{version}"
  license "MIT"

  on_macos do
    depends_on macos: :sequoia
    on_arm do
{choice("macos-arm64")}    end
    on_intel do
{choice("macos-x64")}    end
  end

  on_linux do
    on_arm do
{choice("linux-arm64")}    end
    on_intel do
{choice("linux-x64")}    end
  end

  def install
    bin.install "blood-mailtrap"
  end

  service do
    run opt_bin/"blood-mailtrap"
    keep_alive true
  end

  test do
    assert_match version.to_s, shell_output("#{{bin}}/blood-mailtrap --version")
  end
end
'''
url, hash = file("blood-mailtrap-windows-x64.zip")
manifest = {
    "version": version, "description": about, "homepage": home, "license": "MIT",
    "architecture": {"64bit": {"url": url, "hash": hash}},
    "bin": "blood-mailtrap.exe",
    "checkver": "github",
    "autoupdate": {"architecture": {"64bit": {"url": f"{home}/releases/download/v$version/blood-mailtrap-windows-x64.zip"}}},
}
open(f"{folder}/blood-mailtrap.rb", "w", newline="\n").write(formula)
open(f"{folder}/blood-mailtrap.json", "w", newline="\n").write(json.dumps(manifest, indent=4) + "\n")
