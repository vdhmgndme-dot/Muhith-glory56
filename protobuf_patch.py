"""
Compatibility patch for google.protobuf runtime_version issue.
Run this before importing any pb2 files.
"""
import sys

try:
    from google.protobuf import runtime_version
except ImportError:
    # Create a fake runtime_version module for older protobuf versions
    import types
    import google.protobuf
    
    fake_module = types.ModuleType('google.protobuf.runtime_version')
    fake_module.OSS_DOMAIN_PARALLEL = 'python'
    fake_module.VersionError = RuntimeError
    fake_module.ValidateProtobufRuntimeVersion = lambda *args, **kwargs: None
    fake_module.Domain = type('Domain', (), {'GOOGLE_INTERNAL': 1, 'PUBLIC': 2})()
    
    sys.modules['google.protobuf.runtime_version'] = fake_module
    google.protobuf.runtime_version = fake_module

print("[PATCH] protobuf runtime_version compatibility applied")
