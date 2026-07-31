#!/usr/bin/env python3
"""
WiFi Password Extractor v2.0
For authorized penetration testing only.
"""

import subprocess
import re
import sys
import json
import argparse
from typing import List, Dict, Optional

# ╔══════════════════════════════════════════════════════════════╗
# ║           The Cyber Bite                                    ║
# ║     (I have permission and am authorized                    ║
# ║      to perform this pentest)                               ║
# ╚══════════════════════════════════════════════════════════════╝

def get_raw_profiles() -> str:
    """Get raw output of netsh wlan show profiles."""
    try:
        result = subprocess.run(
            ["netsh", "wlan", "show", "profiles"],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=30
        )
        if result.returncode != 0:
            print(f"[!] Error: {result.stderr.strip()}")
            sys.exit(1)
        return result.stdout
    except FileNotFoundError:
        print("[!] netsh not found. Are you on Windows?")
        sys.exit(1)
    except subprocess.TimeoutExpired:
        print("[!] Command timed out.")
        sys.exit(1)

def extract_profile_names(raw: str) -> List[str]:
    """Extract WiFi profile names, locale-agnostic."""
    profiles = []
    for line in raw.splitlines():
        if ":" in line:
            parts = line.split(":", 1)
            key_part = parts[0].strip().lower()
            value = parts[1].strip()
            if "profile" in key_part or "profil" in key_part or "perfil" in key_part:
                if value and value not in profiles:
                    profiles.append(value)
    return profiles

def get_profile_detail(ssid: str) -> Optional[str]:
    """Get detailed profile info including password."""
    try:
        result = subprocess.run(
            ["netsh", "wlan", "show", "profile", f"name={ssid}", "key=clear"],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=15
        )
        if result.returncode != 0:
            return None
        return result.stdout
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return None

def extract_password(detail: str) -> Optional[str]:
    """Extract the Wi-Fi password from profile details."""
    for line in detail.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("key content"):
            parts = stripped.split(":", 1)
            if len(parts) == 2:
                return parts[1].strip()
    
    match = re.search(r'Key\s*Content\s*:\s*(.+)', detail, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    
    return None

def extract_security_type(detail: str) -> str:
    """Extract the authentication/security type."""
    match = re.search(r'Authentication\s*:\s*(.+)', detail, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return "Unknown"

def extract_ssid_from_detail(detail: str) -> str:
    """Extract actual SSID name from profile detail."""
    match = re.search(r'SSID name\s*:\s*"([^"]+)"', detail)
    if match:
        return match.group(1)
    return "Unknown"

def get_wifi_info(profiles: List[str]) -> List[Dict]:
    """Get password and security info for all profiles."""
    results = []
    
    for ssid in profiles:
        detail = get_profile_detail(ssid)
        if detail is None:
            results.append({
                "name": ssid,
                "password": "[ERROR: Could not access profile]",
                "security": "Unknown",
                "status": "error"
            })
            continue
        
        password = extract_password(detail)
        security = extract_security_type(detail)
        actual_ssid = extract_ssid_from_detail(detail)
        
        results.append({
            "name": ssid,
            "actual_ssid": actual_ssid,
            "password": password if password else "[Not found / No password stored]",
            "security": security,
            "status": "ok"
        })
    
    return results

def get_connected_ssid() -> Optional[str]:
    """Get currently connected Wi-Fi SSID."""
    try:
        result = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=15
        )
        
        for line in result.stdout.splitlines():
            stripped = line.strip()
            if "SSID" in stripped and "BSSID" not in stripped:
                parts = stripped.split(":", 1)
                if len(parts) == 2:
                    ssid = parts[1].strip()
                    if ssid:
                        return ssid
        return None
    except:
        return None

def display_interactive(results: List[Dict]):
    """Interactive display with numbered menu."""
    connected_ssid = get_connected_ssid()
    
    print("\n" + "=" * 60)
    print("  WIFI PASSWORD VIEWER (Authorized Pentest)")
    print("=" * 60)
    
    if connected_ssid:
        print(f"\n  [!] Currently connected to: {connected_ssid}")
    
    print(f"\n  Found {len(results)} WiFi profile(s):\n")
    
    for i, entry in enumerate(results, 1):
        conn_indicator = ""
        if connected_ssid and (entry["name"] == connected_ssid or entry["actual_ssid"] == connected_ssid):
            conn_indicator = " [CONNECTED]"
        
        print(f"  [{i}] {entry['name']}{conn_indicator}")
    
    try:
        choice = input(f"\n  Choose profile (1-{len(results)}), or 'a' for all: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\n\n  Exiting...")
        sys.exit(0)
    
    if choice == 'a':
        print("\n" + "-" * 60)
        for entry in results:
            print(f"\n  SSID         : {entry['name']}")
            print(f"  Actual SSID  : {entry['actual_ssid']}")
            print(f"  Security     : {entry['security']}")
            print(f"  Password     : {entry['password']}")
            print("-" * 60)
    else:
        try:
            idx = int(choice) - 1
            entry = results[idx]
            print("\n" + "-" * 60)
            print(f"\n  SSID         : {entry['name']}")
            print(f"  Actual SSID  : {entry['actual_ssid']}")
            print(f"  Security     : {entry['security']}")
            print(f"  Password     : {entry['password']}")
            print("\n" + "-" * 60)
        except (ValueError, IndexError):
            print("\n  [!] Invalid choice.")

def display_json(results: List[Dict]):
    """JSON output for programmatic use."""
    print(json.dumps(results, indent=2, ensure_ascii=False))

def display_all(results: List[Dict]):
    """Display all profiles in a clean table."""
    print(f"\n{'SSID':<30} {'Actual SSID':<25} {'Security':<18} {'Password':<30}")
    print("=" * 103)
    for entry in results:
        pwd = entry['password']
        if len(pwd) > 28:
            pwd = pwd[:25] + "..."
        print(f"{entry['name']:<30} {entry['actual_ssid']:<25} {entry['security']:<18} {pwd:<30}")

def main():
    parser = argparse.ArgumentParser(
        description="WiFi Password Viewer - Authorized Penetration Testing Tool",
        epilog="Usage: python wifi_viewer.py --all   (show all passwords)\n"
               "       python wifi_viewer.py --json  (JSON output)\n"
               "       python wifi_viewer.py         (interactive mode)"
    )
    parser.add_argument('--all', action='store_true', help='Show all passwords at once')
    parser.add_argument('--json', action='store_true', help='Output as JSON')
    parser.add_argument('--ssid', type=str, help='Get password for a specific SSID')
    args = parser.parse_args()
    
    try:
        admin_check = subprocess.run(
            ["netsh", "wlan", "show", "profiles"],
            capture_output=True, text=True, timeout=10
        )
    except:
        print("[!] Cannot run netsh. Ensure you're on Windows.")
        sys.exit(1)
    
    raw = get_raw_profiles()
    profiles = extract_profile_names(raw)
    
    if not profiles:
        print("[!] No WiFi profiles found on this system.")
        sys.exit(0)
    
    if args.ssid:
        profiles = [p for p in profiles if args.ssid.lower() in p.lower()]
        if not profiles:
            print(f"[!] No profiles matching '{args.ssid}'")
            sys.exit(1)
    
    info = get_wifi_info(profiles)
    
    if args.json:
        display_json(info)
    elif args.all:
        display_all(info)
    else:
        display_interactive(info)

if __name__ == '__main__':
    main()