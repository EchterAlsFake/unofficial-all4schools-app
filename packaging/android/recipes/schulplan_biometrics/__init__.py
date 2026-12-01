"""Compile the JNI bridge for Schulplan's hardware-backed biometric vault."""

from hashlib import sha256
from pathlib import Path
import shlex
import subprocess

from pythonforandroid.recipe import Recipe


class BiometricsRecipe(Recipe):
    version = "1"
    built_libraries = {"libschulplan_biometrics.so": "."}

    def should_build(self, arch):
        stamp = Path(self.get_build_dir(arch.arch)) / "source.sha256"
        return (super().should_build(arch) or not stamp.is_file()
                or stamp.read_text() != self.source_digest())

    def source_digest(self):
        return sha256((Path(self.get_recipe_dir()) / "biometrics.c").read_bytes()).hexdigest()

    def build_arch(self, arch):
        env = self.get_recipe_env(arch)
        build = Path(self.get_build_dir(arch.arch))
        build.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [*shlex.split(env["CC"]), "-fPIC", "-shared", "-O2",
             str(Path(self.get_recipe_dir()) / "biometrics.c"),
             "-Wl,-soname,libschulplan_biometrics.so",
             "-o", str(build / "libschulplan_biometrics.so")],
            env=env, check=True,
        )
        (build / "source.sha256").write_text(self.source_digest())


recipe = BiometricsRecipe()
