packer {
  required_plugins {
    qemu = {
      source = "github.com/hashicorp/qemu"
      version = ">= 1.1.0"
    }
  }
}

variable "iso_file" {
  type = string
  default = "kali-linux-2026.3-installer-amd64.iso"
}

variable "iso_checksum" {
  type = string
  default = "sha256:db9cbed33edb45727d16911813c2434fcd1419585007884153be22a03b30ec2f"
}

variable "username" {
  type = string
  sensitive = true
}

variable "password" {
  type = string
  sensitive = true
}

source "qemu" "kali" {
  iso_url = "${path.root}/offline/iso/${var.iso_file}"
  iso_checksum = var.iso_checksum

  output_directory = "${path.root}/output"
  vm_name = "kali.qcow2"
  format = "qcow2"
  disk_size = "40G"
  disk_interface = "virtio"
  net_device = "virtio-net"

  accelerator = "kvm"
  cpus = 2
  memory = 4096
  headless = true

  http_content = {
    "/preseed.cfg" = templatefile("${abspath(path.root)}/http/preseed.cfg", {
      username = var.username
      password = var.password
    })
  }
  boot_wait = "5s"
  boot_command = [
    "<esc><wait>",
    "/install.amd/vmlinuz initrd=/install.amd/initrd.gz ",
    "auto=true priority=critical ",
    "url=http://{{ .HTTPIP }}:{{ .HTTPPort }}/preseed.cfg ",
    "locale=en_US.UTF-8 keymap=us hostname=kali domain=lab ",
    "net.ifnames=0 biosdevname=0 ",
    "--- quiet<enter>",
  ]

  communicator = "ssh"
  ssh_username = var.username
  ssh_password = var.password
  ssh_timeout = "90m"
  shutdown_command = "echo '${var.password}' | sudo -S systemctl poweroff"
}

build {
  sources = ["source.qemu.kali"]

  provisioner "shell" {
    script = "${path.root}/scripts/01-install-tools.sh"
    execute_command = "echo '${var.password}' | sudo -S -E bash '{{ .Path }}'"
  }
}
