# 优化模式

修复了 `performance-optimization` 技能步骤 3 中指定的反模式。该技能规定了要查找的规则和签名；该文件显示了一种具体实现。在第 2 步确定瓶颈后打开您需要的部分 - 这并不意味着从上到下阅读。

检查表、测量命令、TTFB诊断和缓存read/write策略位于`../../../references/performance-checklist.md`中。

## N+1 查询（后端）

```typescript
// BAD：N+1 — 所有者的每个任务一次查询
const tasks = await db.tasks.findMany();
for (const task of tasks) {
  task.owner = await db.users.findUnique({ where: { id: task.ownerId } });
}

// GOOD：使用join/include进行单个查询
const tasks = await db.tasks.findMany({
  include: { owner: true },
});
```

## 无界数据获取

```typescript
// BAD：获取所有记录
const allTasks = await db.tasks.findMany();

// GOOD：有限制的分页
const tasks = await db.tasks.findMany({
  take: 20,
  skip: (page - 1) * 20,
  orderBy: { createdAt: 'desc' },
});
```

## 忽略索引的查询

“添加索引”是猜测。查询计划是测量：

```sql
EXPLAIN ANALYZE
SELECT id, title FROM tasks
WHERE owner_id = 42 ORDER BY created_at DESC LIMIT 20;
```

输出中的三件事决定了修复：

| 你所看到的|这意味着什么 |
|---|---|
| `Seq Scan` 在您期望索引的大表上 |此谓词没有可用的索引 |
| 估计 `rows=` 与实际情况相差一个数量级|过时的统计数据；规划者正在选择错误的信息|
| 扫描上方的 `Sort` 节点 |索引覆盖了过滤器，但不覆盖 `ORDER BY` |

**查询形状**的索引，而不是孤立的列。在复合索引中，首先是等式列，然后是范围列或排序列：

```sql
CREATE INDEX idx_tasks_owner_created ON tasks (owner_id, created_at DESC);
```

**当索引无济于事时：**

| 情况|为什么 |
|---|---|
| 低选择性，查询主导值（占 95% `active` 的 `status` 列，按 `active` 进行过滤）|顺序扫描确实更便宜；规划者将忽略索引。对稀有值进行过滤是相反的情况，部分索引可以很好地发挥作用 |
| 前导通配符 (`LIKE '%term'`) | B 树无法在没有前缀的情况下进行查找；需要三元组或全文 |
| 列上的函数 (`WHERE lower(email) = ?`) |普通列索引无法使用；改为索引表达式 |
| 写重表 |每个索引都是对每个 `INSERT`/`UPDATE` 征税；衡量写入成本，而不仅仅是读取增益 |

之后重新运行`EXPLAIN ANALYZE`。未更改计划的索引是恢复（第 4 步），并且它不是免费的：每次写入仍然会产生费用。

## 连接池耗尽

签名很独特：**每个**端点都会立即变慢，缓慢的时间花在等待连接而不是执行上，并且数据库报告大部分是空闲会话。

```typescript
// BAD：每个请求或每个模块一个池 - 在无服务器下，此数量会成倍增加
// 按实例计数并耗尽数据库的连接限制
// GOOD：每个进程一个池，其大小根据数据库的上限进行调整
const pool = new Pool({
  max: 10,                        // instances × max must stay under max_connections
  idleTimeoutMillis: 30_000,
  connectionTimeoutMillis: 5_000, // fail fast instead of queueing forever
});
```

**越大并不意味着更快。** 大于数据库可以并发执行的池只会将队列从您的应用程序重新定位到数据库，而在数据库中很难看到。当实例计数不受限制（无服务器、自动缩放）时，多路复用连接的代理（pgbouncer、RDS 代理）是解决方案，而不是更高的`max`。

## 缺失图像优化（前端）

```html
<!-- BAD: No dimensions, no format optimization -->
<img src="/hero.jpg" />

<!-- GOOD: Hero / LCP image — art direction + resolution switching, high priority -->
<!--
  Two techniques combined:
  - Art direction (media): different crop/composition per breakpoint
  - Resolution switching (srcset + sizes): right file size per screen density
-->
<picture>
  <!-- Mobile: portrait crop (8:10) -->
  <source
    media="(max-width: 767px)"
    srcset="/hero-mobile-400.avif 400w, /hero-mobile-800.avif 800w"
    sizes="100vw"
    width="800"
    height="1000"
    type="image/avif"
  />
  <source
    media="(max-width: 767px)"
    srcset="/hero-mobile-400.webp 400w, /hero-mobile-800.webp 800w"
    sizes="100vw"
    width="800"
    height="1000"
    type="image/webp"
  />
  <!-- Desktop: landscape crop (2:1) -->
  <source
    srcset="/hero-800.avif 800w, /hero-1200.avif 1200w, /hero-1600.avif 1600w"
    sizes="(max-width: 1200px) 100vw, 1200px"
    width="1200"
    height="600"
    type="image/avif"
  />
  <source
    srcset="/hero-800.webp 800w, /hero-1200.webp 1200w, /hero-1600.webp 1600w"
    sizes="(max-width: 1200px) 100vw, 1200px"
    width="1200"
    height="600"
    type="image/webp"
  />
  <img
    src="/hero-desktop.jpg"
    width="1200"
    height="600"
    fetchpriority="high"
    alt="Hero image description"
  />
</picture>

<!-- GOOD: Below-the-fold image — lazy loaded + async decoding -->
<img
  src="/content.webp"
  width="800"
  height="400"
  loading="lazy"
  decoding="async"
  alt="Content image description"
/>
```

## 不必要的重新渲染（React）

```tsx
// BAD：在每次渲染时创建新对象，导致子级重新渲染
function TaskList() {
  return <TaskFilters options={{ sortBy: 'date', order: 'desc' }} />;
}

// GOOD：稳定参考
const DEFAULT_OPTIONS = { sortBy: 'date', order: 'desc' } as const;
function TaskList() {
  return <TaskFilters options={DEFAULT_OPTIONS} />;
}

// 对昂贵的组件使用 React.memo
const TaskItem = React.memo(function TaskItem({ task }: Props) {
  return <div>{/* expensive render */}</div>;
});

// 使用 useMemo 进行昂贵的计算
function TaskStats({ tasks }: Props) {
  const stats = useMemo(() => calculateStats(tasks), [tasks]);
  return <div>{stats.completed} / {stats.total}</div>;
}
```

## 大捆尺寸

```typescript
// 现代捆绑器（Vite、webpack 5+）通过自动树摇动处理命名导入，
// 前提是依赖项ESM并且在package.json中标记为`sideEffects: false`。
// 在更改导入样式之前进行配置 - 真正的收益来自拆分和延迟加载。

// GOOD：动态导入重型、很少使用的功能
const ChartLibrary = lazy(() => import('./ChartLibrary'));

// GOOD：Suspense 中的路由级代码分割
const SettingsPage = lazy(() => import('./pages/Settings'));

function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <SettingsPage />
    </Suspense>
  );
}
```

## 缺少缓存（后端）

缓存生成成本高昂的内容，并且读取的频率远高于其更改的频率。缓存一个已经很快的查询会增加一个网络跃点、一个陈旧错误和一个需要维护的驱逐策略，但没有任何回报。

**故意选择图层：**

| 层|可见 |使用时 |成本|
|---|---|---|---|
| 进程内（`Map`、LRU）|一个实例 |小、热、每个实例的陈旧性是可以接受的 |每个实例独立漂移；失效仅达到一个|
| 共享（Redis、Memcached）|所有实例 |实例必须一致，否则重新计算该值的成本很高 |一个网络跃点，以及另一个要运行和监控的服务 |
| CDN / 边缘 |大家，按照URL |对于给定的密钥，响应是公开的且相同的 |无效是最困难的部分；假设您无法快速回忆起不良反应 |

```typescript
// 缓存经常读取、很少更改的数据
const CACHE_TTL = 5 * 60 * 1000; // 5 minutes
let cachedConfig: AppConfig | null = null;
let cacheExpiry = 0;

async function getAppConfig(): Promise<AppConfig> {
  if (cachedConfig && Date.now() < cacheExpiry) {
    return cachedConfig;
  }
  cachedConfig = await db.config.findFirst();
  cacheExpiry = Date.now() + CACHE_TTL;
  return cachedConfig;
}

// HTTP 缓存静态资源的标头
app.use('/static', express.static('public', {
  maxAge: '1y',           // Cache for 1 year
  immutable: true,        // Never revalidate (use content hashing in filenames)
}));

// API 响应的缓存控制
res.set('Cache-Control', 'public, max-age=300'); // 5 minutes
```

**密钥设计决定正确性。** 更改响应的每个输入都属于密钥：租户、区域设置、权限、功能标志。忽略查看器的一个关键是如何将一个用户的数据提供给另一个用户，并且这会带来性能优势。

**选择一种失效策略，而不是三种：**

| 战略|权衡|
|---|---|
| TTL |最简单。您接受 TTL 的陈旧性，因此明确说明可接受的窗口 |
| 基于事件或标签|刚开始编写，但编写者现在必须了解缓存拓扑 |
| 版本化密钥 (`user:42:profile:v7`) |永远不要失效，只是停止读取旧密钥。消耗内存直到被驱逐|

**防止踩踏。** 热键过期，每个并发请求都会一起丢失，并且源端会立即完全加载，这就是缓存变成中断而不是阻止中断的原因。当单个请求重新计算时服务陈旧（`stale-while-revalidate`），或者将并发未命中合并到一个正在进行的承诺后面，以便 N 个服务员导致一次重新计算。

**不要缓存：**任何因过时而导致正确性错误的内容（余额、权限、结帐时的库存），或无法识别用户的密钥下的每用户数据。请参阅 `../../../references/performance-checklist.md#caching-strategies` 了解请求合并、写入策略、负缓存和缓存检查表。
