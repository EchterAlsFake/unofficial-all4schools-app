"""Build the locked PyCA Cryptography release for the vault on Android."""

from pythonforandroid.recipes.cryptography import CryptographyRecipe


class SchulplanCryptographyRecipe(CryptographyRecipe):
    version = "50.0.2"
    url = "https://files.pythonhosted.org/packages/source/c/cryptography/cryptography-{version}.tar.gz"
    sha256sum = "7b46165bb56eb4704e2eaaf86f3c940d19154535d9b0ca7d6d590b04060e00d5"


recipe = SchulplanCryptographyRecipe()
