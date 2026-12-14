# Author: Nexterday (https://github.com/Nexterday)
# Copyright (c) 2026 ETH Zurich
# License: GNU General Public License v3.0 (GPL-3.0)
packer {
  required_plugins {
    qemu = {
      version = ">= 1.1.0"
      source  = "github.com/hashicorp/qemu"
    }
    vmware = {
      version = ">= 1.0.11"
      source  = "github.com/hashicorp/vmware"
    }
  }
}

variable "ubuntu_iso_url" {
  type    = string
  default = "https://releases.ubuntu.com/24.04.1/ubuntu-24.04.1-live-server-amd64.iso"
}

variable "ubuntu_iso_checksum" {
  type    = string
  default = "sha256:e240e4b801f7bb68c20d1356b60968ad0c33a41d00d828e74ceb3364a0317be9"
}

variable "vm_name" {
  type    = string
  default = "seb-server-3-appliance"
}

variable "ssh_username" {
  type    = string
  default = "sebadmin"
}

variable "ssh_password" {
  type      = string
  sensitive = true
  default   = "sebadmin-build-temp"
}

# QEMU / Proxmox QCOW2 Builder
source "qemu" "proxmox_qcow2" {
  vm_name          = "${var.vm_name}.qcow2"
  iso_url          = var.ubuntu_iso_url
  iso_checksum     = var.ubuntu_iso_checksum
  output_directory = "output-proxmox"
  format           = "qcow2"
  disk_size        = "40G"
  cpus             = 4
  memory           = 8192
  accelerator      = "kvm"
  headless         = true
  http_directory   = "cloud-init"
  ssh_username     = var.ssh_username
  ssh_password     = var.ssh_password
  ssh_timeout      = "25m"

  boot_wait = "5s"
  boot_command = [
    "c<wait>",
    "linux /casper/vmlinuz quiet autoinstall ds=nocloud-net\;s=http://{{ .HTTPIP }}:{{ .HTTPPort }}/ ---<enter>",
    "initrd /casper/initrd<enter>",
    "boot<enter>"
  ]
  shutdown_command = "echo '${var.ssh_password}' | sudo -S shutdown -P now"
}

# VMware / OVA Builder
source "vmware-iso" "vmware_ova" {
  vm_name          = var.vm_name
  iso_url          = var.ubuntu_iso_url
  iso_checksum     = var.ubuntu_iso_checksum
  output_directory = "output-ova"
  format           = "ova"
  disk_size        = 40960
  cpus             = 4
  memory           = 8192
  headless         = true
  guest_os_type    = "ubuntu-64"
  http_directory   = "cloud-init"
  ssh_username     = var.ssh_username
  ssh_password     = var.ssh_password
  ssh_timeout      = "25m"

  boot_wait = "5s"
  boot_command = [
    "c<wait>",
    "linux /casper/vmlinuz quiet autoinstall ds=nocloud-net\;s=http://{{ .HTTPIP }}:{{ .HTTPPort }}/ ---<enter>",
    "initrd /casper/initrd<enter>",
    "boot<enter>"
  ]
  shutdown_command = "echo '${var.ssh_password}' | sudo -S shutdown -P now"
}

build {
  name    = "seb-server-3-turnkey-appliance"
  sources = ["source.qemu.proxmox_qcow2", "source.vmware-iso.vmware_ova"]

  # Upload unified wizard repository into temporary staging folder
  provisioner "file" {
    source      = "../"
    destination = "/tmp/seb-wizard-src"
  }

  # Install Go binary, Python bootstrapper, Caddy, official seb-server-setup, and seal VM
  provisioner "shell" {
    inline = [
      "set -euxo pipefail",
      "sudo apt-get update",
      "sudo apt-get install -y docker.io docker-compose-v2 caddy python3 git golang-go curl",
      "sudo systemctl enable --now docker caddy",
      "sudo usermod -aG docker ${var.ssh_username}",

      "# Clone official SEB Server 3.0 setup template",
      "sudo git clone https://github.com/SafeExamBrowser/seb-server-setup.git /opt/seb-server-setup",

      "# Build Go single-binary setup wizard",
      "cd /tmp/seb-wizard-src/go-installer && go build -o seb-wizard main.go",
      "sudo mkdir -p /opt/seb-server-wizard/bootstrap /var/lib/seb-server",
      "sudo cp /tmp/seb-wizard-src/go-installer/seb-wizard /opt/seb-server-wizard/",
      "sudo cp -r /tmp/seb-wizard-src/ui /opt/seb-server-wizard/ui",
      "sudo cp /tmp/seb-wizard-src/bootstrap/post_boot_bootstrap.py /opt/seb-server-wizard/bootstrap/",
      "sudo chmod +x /opt/seb-server-wizard/seb-wizard /opt/seb-server-wizard/bootstrap/post_boot_bootstrap.py",

      "# Install and enable first-boot systemd unit",
      "sudo cp /tmp/seb-wizard-src/systemd/seb-firstboot-wizard.service /etc/systemd/system/",
      "sudo systemctl daemon-reload",
      "sudo systemctl enable seb-firstboot-wizard.service",

      "# Clean build artifacts and ensure stamp file is absent before export",
      "sudo rm -rf /tmp/seb-wizard-src /var/lib/seb-server/.wizard-completed",
      "sudo cloud-init clean --logs"
    ]
  }
}
