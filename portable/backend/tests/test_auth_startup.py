import asyncio
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from app.settings import Settings
from app.main import create_app

class AuthStartupTest(unittest.TestCase):
    def test_unresolved_vault_reference_rejected_before_database_init(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings=Settings(str(Path(tmp)/"test.db"),"mock","deterministic-demo","","","synthetic-token-long-enough-123")
            for token in ("@Microsoft.KeyVault(SecretUri=https://example.vault.azure.net/secrets/token/)"," @MICROSOFT.KEYVAULT(SecretUri=synthetic)","short"):
                with self.subTest(token=token), patch("app.main.Store.init") as init:
                    app=create_app(replace(settings,token=token))
                    async def start():
                        async with app.router.lifespan_context(app):
                            self.fail("Startup must fail closed")
                    with self.assertRaisesRegex(RuntimeError,"resolved FACTORY_TOKEN"):
                        asyncio.run(start())
                    init.assert_not_called()
            app=create_app(settings)
            async def valid():
                async with app.router.lifespan_context(app):
                    self.assertTrue(Path(settings.db).exists())
            asyncio.run(valid())
