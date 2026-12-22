
import secrets


def issue(scenario):
    return "G07{" + scenario + "_" + secrets.token_hex(24) + "}"
