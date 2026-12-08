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
