# 最简单使用流程

以后不用记命令，直接用可视化后台。

## 1. 打开后台

进入项目文件夹：

```text
C:\Users\小懒儿\Desktop\blog-project
```

双击：

```text
OPEN_DASHBOARD.vbs
```

浏览器会打开：

```text
http://127.0.0.1:8787
```

## 2. 第一次设置

在后台里填：

- OpenAI API Key
- 模型名称
- API Base URL
- 接口格式
- 鉴权方式
- GitHub 仓库地址
- Git 用户名
- Git 邮箱

先点“测试 OpenAI API”，确认 Key 和模型可用，再保存发布设置。

Right Code 推荐配置：

```text
服务商预设：Right Code
API Base URL：https://www.right.codes/codex/v1
接口格式：Responses API
鉴权方式：Authorization: Bearer
```

如果提示“API Key 不允许访问该渠道”，需要在 Right Code 的令牌管理里为该令牌开启 `codex` 渠道权限。

其他中转站选择“自定义中转站”，填写服务商提供的 OpenAI 兼容 Base URL。若不支持 Responses API，可切换为 Chat Completions。

## 3. 日常更新文章

在后台的“关键词库”里添加关键词，例如：

```csv
keyword
best jewelry organizer
best makeup organizer
best shoe rack
```

然后点：

```text
生成 1 篇
```

或：

```text
生成全部新文章
```

系统会自动：

```text
读取关键词
-> 跳过已经生成过的文章
-> 生成 SEO 文章
-> 构建 Hugo 网站
```

如果页面显示“待生成关键词 0 个”，说明当前关键词都已经生成过，需要先添加新关键词。

如果想用 AI 重新生成已有关键词的文章，点击：

```text
重写当前关键词并发布
```

该操作会覆盖关键词对应的已有文章，然后自动提交并推送到 GitHub。

## 4. 预览网站

点：

```text
打开预览
```

网站地址：

```text
http://localhost:1313
```

## 5. 发布网站

点：

```text
生成并发布到 GitHub
```

系统会自动：

```text
生成新文章
-> 构建网站
-> Git commit
-> Git push
-> 触发 GitHub / Netlify 部署
```

## 6. 自动每天更新

项目已经配置：

```text
.github/workflows/daily-articles.yml
```

默认每天北京时间 08:00 自动生成 1 篇新文章。

你只需要在 GitHub 仓库添加 Secret：

```text
OPENAI_API_KEY
```

以后持续维护：

```text
keywords.csv
```

就可以每天自动更新文章。

## 你真正需要记住的

```text
双击 OPEN_DASHBOARD.vbs
-> 添加关键词
-> 点生成文章
-> 点打开预览
-> 点一键更新并发布
```
