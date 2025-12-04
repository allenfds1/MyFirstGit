from modelscope.hub.snapshot_download import snapshot_download

# 下载模型到指定目录
snapshot_download(
    'allenai/olmOCR-7B-0825-FP8', 
    cache_dir='/root/autodl-tmp/olmOCR-7B-0825-FP8'
)