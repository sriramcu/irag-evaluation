import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from irag.models.cache_files import inference_snapshot, validate_snapshot

class PrefetchTests(unittest.TestCase):
    def test_offline_partial_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'snapshots'/'revision';p.mkdir(parents=True)
            (p/'config.json').write_text('{}')
            (p/'tokenizer_config.json').write_text('{}')
            (p/'tokenizer.json').write_text('{}')
            (p/'model.safetensors.index.json').write_text(json.dumps({'weight_map':{'x':'model-00001-of-00001.safetensors'}}))
            shard=p/'model-00001-of-00001.safetensors';shard.write_bytes(b'fake')
            hub=SimpleNamespace(hf_hub_download=Mock(return_value=str(p/'config.json')),snapshot_download=Mock(return_value=str(p)))
            with patch.dict(sys.modules,{'huggingface_hub':hub}):
                self.assertEqual(inference_snapshot('test/model','revision',True,tokenizer=True),p)
                hub.snapshot_download.assert_not_called()
                hub.hf_hub_download.assert_called_once_with(repo_id='test/model',filename='config.json',revision='revision',local_files_only=True)
                self.assertEqual(inference_snapshot('test/model','revision',False,tokenizer=True),p)
                self.assertIn('original/*',hub.snapshot_download.call_args.kwargs['ignore_patterns'])
                shard.unlink()
                with self.assertRaises(FileNotFoundError):inference_snapshot('test/model','revision',True,tokenizer=True)

    def test_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'adapter_config.json').write_text('{}')
            (p/'adapter_model.safetensors').write_bytes(b'fake')
            self.assertEqual(validate_snapshot(p,adapter=True),p)
            with self.assertRaises(FileNotFoundError):validate_snapshot(p,adapter=True,tokenizer=True)
