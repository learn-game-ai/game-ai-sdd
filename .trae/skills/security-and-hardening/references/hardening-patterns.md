# 硬化图案

`security-and-hardening` 技能的代码模式和决策辅助。该技能规定了每条规则；该文件展示了它的一种具体实现。当您到达该代码时，打开您需要的部分 - 它并不意味着从上到下阅读。

共享清单（威胁建模、预提交检查、安全标头、CORS、包管理器矩阵、安装脚本门和OWASP快速参考表）位于`../../../references/security-checklist.md`中。

## OWASP 十大预防模式

这些是预防模式，而不是排名。对于 2021 年订购，请参阅 `../../../references/security-checklist.md#owasp-top-10-quick-reference` 中的快速参考表。

### 注射

```typescript
// BAD：SQL通过字符串连接注入
const query = `SELECT * FROM users WHERE id = '${userId}'`;

// GOOD：参数化查询
const user = await db.query('SELECT * FROM users WHERE id = $1', [userId]);

// GOOD：带有参数化输入的ORM
const user = await prisma.user.findUnique({ where: { id: userId } });
```

### 身份验证被破坏

```typescript
// 密码散列
import { hash, compare } from 'bcrypt';

const SALT_ROUNDS = 12;
const hashedPassword = await hash(plaintext, SALT_ROUNDS);
const isValid = await compare(plaintext, hashedPassword);

// 会话管理
app.use(session({
  secret: process.env.SESSION_SECRET,  // From environment, not code
  resave: false,
  saveUninitialized: false,
  cookie: {
    httpOnly: true,     // Not accessible via JavaScript
    secure: true,       // HTTPS only
    sameSite: 'lax',    // CSRF protection
    maxAge: 24 * 60 * 60 * 1000,  // 24 hours
  },
}));
```

### 跨站脚本 (XSS)

```typescript
// BAD：将用户输入呈现为HTML
element.innerHTML = userInput;

// GOOD：使用框架自动转义（React 默认情况下这样做）
return <div>{userInput}</div>;

// 如果您MUST渲染HTML，请先清理
import DOMPurify from 'dompurify';
const clean = DOMPurify.sanitize(userInput);
```

### 访问控制损坏

```typescript
// 始终检查授权，而不仅仅是身份验证
app.patch('/api/tasks/:id', authenticate, async (req, res) => {
  const task = await taskService.findById(req.params.id);

  // 检查经过身份验证的用户是否拥有该资源
  if (task.ownerId !== req.user.id) {
    return res.status(403).json({
      error: { code: 'FORBIDDEN', message: 'Not authorized to modify this task' }
    });
  }

  // 继续更新
  const updated = await taskService.update(req.params.id, req.body);
  return res.json(updated);
});
```

### 安全配置错误

```typescript
// 安全标头（Express 使用头盔）
import helmet from 'helmet';
app.use(helmet());

// 内容安全政策
app.use(helmet.contentSecurityPolicy({
  directives: {
    defaultSrc: ["'self'"],
    scriptSrc: ["'self'"],
    styleSrc: ["'self'", "'unsafe-inline'"],  // Tighten if possible
    imgSrc: ["'self'", 'data:', 'https:'],
    connectSrc: ["'self'"],
  },
}));

// CORS — 仅限于已知来源
app.use(cors({
  origin: process.env.ALLOWED_ORIGINS?.split(',') || 'http://localhost:3000',
  credentials: true,
}));
```

### 敏感数据暴露

```typescript
// 切勿在 API 响应中返回敏感字段
function sanitizeUser(user: UserRecord): PublicUser {
  const { passwordHash, resetToken, ...publicFields } = user;
  return publicFields;
}

// 使用环境变量作为机密
const API_KEY = process.env.STRIPE_API_KEY;
if (!API_KEY) throw new Error('STRIPE_API_KEY not configured');
```

### 服务器端请求伪造 (SSRF)

每当服务器获取受用户影响的 URL 时 - webhook、“从 URL 导入”、图像代理、链接预览 - 攻击者就可以将其瞄准内部服务（云元数据、`localhost`、私有 IP）。

```typescript
// BAD：获取用户给你的任何内容
await fetch(req.body.webhookUrl);

// GOOD：白名单方案+主机，如果ANY解析的IP是私有的，则拒绝，禁止重定向
import { lookup } from 'node:dns/promises';
import ipaddr from 'ipaddr.js';

const ALLOWED_HOSTS = new Set(['hooks.example.com']);

async function assertSafeUrl(raw: string): Promise<URL> {
  const url = new URL(raw);
  if (url.protocol !== 'https:') throw new Error('https only');
  if (!ALLOWED_HOSTS.has(url.hostname)) throw new Error('host not allowed');
  // 解析ALL记录；单个 private/reserved 地址未通过检查。
  const addrs = await lookup(url.hostname, { all: true });
  if (addrs.some((a) => ipaddr.parse(a.address).range() !== 'unicast')) {
    throw new Error('private/reserved IP');
  }
  return url;
}

await fetch(await assertSafeUrl(req.body.webhookUrl), { redirect: 'error' });
```

`range() !== 'unicast'` 检查涵盖环回、链接本地 `169.254.169.254`（云元数据、#1SSRF 目标）、跨 IPv4 和 IPv6 的私有和唯一本地范围。

**警告 - 这仍然有一个 TOCTOU 间隙。** `fetch` 在检查后再次解析 DNS，因此攻击者使用短TTL 记录可以在验证和连接之间重新绑定到内部 IP。对于高风险表面，解析一次并连接到固定的 IP，或在前面放置过滤代理 (`request-filtering-agent` / `ssrf-req-filter`)。

## 输入验证模式

### 边界处的模式验证

```typescript
import { z } from 'zod';

const CreateTaskSchema = z.object({
  title: z.string().min(1).max(200).trim(),
  description: z.string().max(2000).optional(),
  priority: z.enum(['low', 'medium', 'high']).default('medium'),
  dueDate: z.string().datetime().optional(),
});

// 在路由处理程序中验证
app.post('/api/tasks', async (req, res) => {
  const result = CreateTaskSchema.safeParse(req.body);
  if (!result.success) {
    return res.status(422).json({
      error: {
        code: 'VALIDATION_ERROR',
        message: 'Invalid input',
        details: result.error.flatten(),
      },
    });
  }
  // result.data 现已输入并验证
  const task = await taskService.create(result.data);
  return res.status(201).json(task);
});
```

### 文件上传安全

```typescript
// 限制文件类型和大小
const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const MAX_SIZE = 5 * 1024 * 1024; // 5MB

function validateUpload(file: UploadedFile) {
  if (!ALLOWED_TYPES.includes(file.mimetype)) {
    throw new ValidationError('File type not allowed');
  }
  if (file.size > MAX_SIZE) {
    throw new ValidationError('File too large (max 5MB)');
  }
  // 不要信任文件扩展名 - 如果重要，请检查魔术字节
}
```

### 对派生路径的破坏性操作

删除、移动或覆盖的安全性取决于指定其目标的值。从内核、作业有效负载或同级服务中读取该值可以证明它“来自”何处，而不是“编写”它的人 - 另一个进程的命令行与表单字段一样受攻击者控制。形状检查（“绝对路径，至少一个目录深”）证明格式良好，但会被误认为是授权；这就是清理例程删除根而不是叶子的方式。

在破坏性调用之前，需要全部三个：已解析的目标位于**允许列表的根**下（在解析符号链接后进行比较，而不是在原始字符串上进行比较）；它至少比根**低**一级，因此根本身永远不是目标；它带有**证据表明它是你的**，请在操作之前以及任何将其删除的拆卸之前阅读 - 否则“不存在”和“不是我的”是无法区分的。拒绝时，记录被拒绝的目标并停止：回退到更广泛的默认路径的清理是它要防止的失败。 `../../../references/security-checklist.md#destructive-path-operations` 中的工作示例。

有两个限制，因为支票读起来比实际情况要强。树中的标记是自认证的 - 任何可以写入其中的标记都可以写入标记 - 因此预期的所有者必须来自经过身份验证的状态，并且标记需要完整性保护（限制性所有权，或 MAC）才能算作授权。解析路径然后对 *name* 进行操作是一场check/use竞赛，无论不受信任的进程可以交换祖先：在共享卷上，通过描述符保存目标并使用 no-follow、根下操作，或确保层次结构在持续时间内不会更改。

## 依赖性审计分类

包管理器审计报告已知的建议；它们不能证明某个包是值得信赖的，或者可以访问易受攻击的代码。使用这个决策树：

```
本机包管理器审核报告漏洞
├── 严重性：严重或高
│ ├── 易受攻击的代码是否可以在运行时、构建、测试或部署路径中访问？
│ │ ├── YES --> 立即修复（更新、修补或替换依赖项）
│ │ └── 否（确认在这些路径中未使用）--> 尽快修复，但不是拦截器
│ └── 有修复吗？
│ ├── YES --> 更新到已打补丁的版本
│ └── 否 --> 检查解决方法，考虑替换依赖项，或添加到允许列表并附上审核日期
├── 严重程度：中等
│ ├── 生产中可以实现吗？ --> 在下一个发布周期修复
│ └── 仅限开发？ --> 方便时修复，跟踪待办事项
└── 严重性：低
    └── 在定期依赖更新期间进行跟踪和修复
```

**关键问题：**
- 易受攻击的函数实际上是在您的代码路径中调用的吗？
- 该依赖项是运行时依赖项还是仅开发依赖项？
- 考虑到您的部署环境（例如，仅客户端应用程序中的服务器端漏洞），该漏洞是否可被利用？

当您推迟修复时，请记录原因并设置审核日期。

## 速率限制

```typescript
import rateLimit from 'express-rate-limit';

// 一般API速率限制
app.use('/api/', rateLimit({
  windowMs: 15 * 60 * 1000, // 15 minutes
  max: 100,                   // 100 requests per window
  standardHeaders: true,
  legacyHeaders: false,
}));

// 对身份验证端点的更严格限制
app.use('/api/auth/', rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 10,  // 10 attempts per 15 minutes
}));
```

**一旦存在多个进程，就会在共享存储中进行计数。** `express-rate-limit` 默认情况下将其计数器保留在进程内存中。在负载均衡器后面，每个实例都有自己的计数，因此有效限制为 `max × instances`；在无服务器或边缘运行时，新的调用从零开始，因此上面的身份验证限制可能永远不会触发。传递共享的`store`（Redis通过`rate-limit-redis`），或使用基于HTTP的限制器，该限制器在长期TCP连接中工作不（例如 `@upstash/ratelimit`）：

```typescript
import { Ratelimit } from '@upstash/ratelimit';
import { Redis } from '@upstash/redis';

const authLimiter = new Ratelimit({
  redis: Redis.fromEnv(),                       // UPSTASH_REDIS_REST_URL + _TOKEN
  limiter: Ratelimit.slidingWindow(10, '15 m'), // 10 attempts per 15 minutes, across all instances
});
const { success } = await authLimiter.limit(`login:${req.ip}`);
if (!success) return res.status(429).end();
```

## 保密管理

```
.env 文件：
  ├── .env.example → 已提交（带有占位符值的模板）
  ├── .env → NOT 已提交（包含真正的秘密）
  └── .env.local → NOT 已提交（本地覆盖）

.gitignore 必须包括：
  .env
  .env.local
  .env.*.local
  *.pem
  *.key
```

**在提交之前始终检查：**
```bash
# 检查是否有意外泄露的秘密
git diff --cached | grep -i "password\|secret\|api_key\|token"
```

**如果秘密被提交，则轮换它。** 删除行或重写历史记录是不够的 - 假设它在到达远程时就被泄露了。首先撤销并重新颁发密钥，然后将其从历史记录中清除。

## 数据分类

添加字段时对个人数据进行分类，以便导出和删除请求稍后可以找到它：

| 班级 |示例 |处理|
|---|---|---|
| **非个人** |聚合、匿名计数 |正常处理|
| **个人 (PII)** |姓名、电子邮件、IP、device/user ID |最小化、访问控制、包含在 export/delete |
| **敏感** |健康、财务、位置、生物识别、政府 ID、任何有关未成年人的信息 |额外的收集基础、更严格的访问、通常加密+审核日志记录 |

## LLM 输出处理

```typescript
// BAD：信任模型输出作为命令或标记
const sql = await llm.generate(`Write SQL for: ${userQuestion}`);
await db.query(sql);                                   // arbitrary query execution
container.innerHTML = await llm.reply(userMessage);   // stored XSS, via the model

// GOOD：模型输出是数据——防御性解析，然后验证，然后编码
let intent;
try {
  intent = CommandSchema.parse(JSON.parse(await llm.replyJson(userMessage)));
} catch {
  throw new ValidationError('unexpected model output'); // JSON.parse or schema failed
}
await runAllowlistedAction(intent.action, intent.params);
container.textContent = await llm.reply(userMessage);
```
