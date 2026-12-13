# this file builds the vm (the computer in which students will attck)
# it installs without internet,from the iso that fetch-offline.sh downloads
#and finally finished vm is saved in target/output


packer {
  required_plugins {
    qemu = {
      source  = "github.com/hashicorp/qemu"
      version = ">= 1.1.0"
    }
  }
}

# debain iso file name
variable "iso_file" {
  type    = string
  default = "debian-13.8.0-amd64-netinst.iso"
}

variable "iso_checksum" {

  default = "sha256:3770c7a54890f7574a68a8b402e553806a81d6bccfb379554caad3a9a857931e"
}
variable "username" {
  sensitive = true
}

variable "password" {
  sensitive = true
}

source "qemu" "target" {
  iso_url = "${path.root}/offline/iso/${var.iso_file}"
  iso_checksum = var.iso_checksum

  output_directory = "${path.root}/output"
  vm_name = "target.qcow2"
  format = "qcow2"
  disk_size  = "20G"
  disk_interface = "virtio"
  net_device = "virtio-net"

  accelerator = "kvm"
  cpus = 1    
  memory = 4096
  headless = true
  provisioner "shell" {
    inline = [
      "echo \"[target] $(hostname) / $(nproc) vCPU / $(free -m | awk '/Mem:/ {print $2}') MiB\"",
      "ip -brief addr show eth0",
      "systemctl is-enabled ssh",
      "ping -c 1 127.0.0.1",
    ]
  }
}
