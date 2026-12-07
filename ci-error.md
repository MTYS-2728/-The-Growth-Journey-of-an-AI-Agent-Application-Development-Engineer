# CI 打包失败日志

```
..................................F..................................... [ 55%]
.........................................................                [100%]
================================== FAILURES ===================================
_______________________ test_prompts_merged_and_private _______________________

    def test_prompts_merged_and_private():
        root = ROOT / "docs/prompts"
>       assert (root / "提示词合辑.md").is_file()
E       AssertionError: assert False
E        +  where False = is_file()
E        +    where is_file = (WindowsPath('D:/a/-The-Growth-Journey-of-an-AI-Agent-Application-Development-Engineer/-The-Growth-Journey-of-an-AI-Agent-Application-Development-Engineer/docs/prompts') / '提示词合辑.md').is_file

tests\test_library_files.py:165: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_library_files.py::test_prompts_merged_and_private - AssertionError: assert False
 +  where False = is_file()
 +    where is_file = (WindowsPath('D:/a/-The-Growth-Journey-of-an-AI-Agent-Application-Development-Engineer/-The-Growth-Journey-of-an-AI-Agent-Application-Development-Engineer/docs/prompts') / '提示词合辑.md').is_file
1 failed, 128 passed in 12.10s
```
