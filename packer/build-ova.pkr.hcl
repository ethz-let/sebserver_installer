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
  default = "https://releases.ubuntu.com/24.04.5/ubuntu-24.04.5-live-server-amd64.iso"
}

variable "ubuntu_iso_checksum" {
  type    = string
  default = "sha256:97f3d7ffb032c3eb3b23d2c8be9cc76e60c2c1f2c0146ba5ba9fe01cafae0fd8"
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

variable "seb_setup_ref" {
  type        = string
  default     = "v3.0.2"
  description = "Tag or branch of SafeExamBrowser/seb-server-setup."
}

variable "prepull_images" {
  type        = bool
  default     = true
  description = "Store the Docker images in the appliance for networks without internet access."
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
    "linux /casper/vmlinuz quiet autoinstall ds=nocloud-net\\;s=http://{{ .HTTPIP }}:{{ .HTTPPort }}/ ---<enter>",
    "initrd /casper/initrd<enter>",
    "boot<enter>"
  ]
  shutdown_command = "echo '${var.ssh_password}' | sudo -S shutdown -P now"
}

# VMware / OVA Builder
source "vmware-iso" "vmware_ova" {
  vm_name              = var.vm_name
  iso_url              = var.ubuntu_iso_url
  iso_checksum         = var.ubuntu_iso_checksum
  output_directory     = "output-ova"
  format               = "ova"
  disk_size            = 40960
  cpus                 = 4
  memory               = 8192
  headless             = true
  guest_os_type        = "ubuntu-64"
  network_adapter_type = "vmxnet3"
  http_directory       = "cloud-init"
  ssh_username         = var.ssh_username
  ssh_password         = var.ssh_password
  ssh_timeout          = "25m"

  boot_wait = "5s"
  boot_command = [
    "c<wait>",
    "linux /casper/vmlinuz quiet autoinstall ds=nocloud-net\\;s=http://{{ .HTTPIP }}:{{ .HTTPPort }}/ ---<enter>",
    "initrd /casper/initrd<enter>",
    "boot<enter>"
  ]
  shutdown_command = "echo '${var.ssh_password}' | sudo -S shutdown -P now"
}

build {
  name    = "seb-server-3-turnkey-appliance"
  sources = ["source.qemu.proxmox_qcow2", "source.vmware-iso.vmware_ova"]

  provisioner "shell" {
    inline = ["mkdir -p /tmp/seb-wizard-src/packer"]
  }

  # Single folders only: the root also holds the output and the ISO cache of Packer.
  provisioner "file" {
    sources     = ["../go-installer", "../ui", "../bootstrap", "../systemd"]
    destination = "/tmp/seb-wizard-src"
  }

  provisioner "file" {
    source      = "scripts"
    destination = "/tmp/seb-wizard-src/packer"
  }

  provisioner "shell" {
    execute_command = "echo '${var.ssh_password}' | sudo -S -p '' env {{ .Vars }} bash '{{ .Path }}'"
    environment_vars = [
      "SEB_SETUP_REF=${var.seb_setup_ref}",
      "PREPULL_IMAGES=${var.prepull_images}",
    ]
    inline = [
      "bash /tmp/seb-wizard-src/packer/scripts/provision.sh /tmp/seb-wizard-src",
      "bash /tmp/seb-wizard-src/packer/scripts/seal.sh ${var.ssh_username}",
    ]
  }
}
