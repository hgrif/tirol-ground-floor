// Validate derived/<plan>/pascal/scene.json against Pascal's own zod schemas (docs/tools/pascal_editor.md).
//
//   PASCAL_CORE_DIR=<dir>/node_modules/@pascal-app/core node scripts/pascal/validate_scene.mjs <scene.json> ...
//
// <dir> is a scratch folder OUTSIDE the repo with `npm install @pascal-app/core@1.1.6` in it. Checks, per file:
// every node with `AnyNode.safeParse`, plus `validateBuildJson` — the pre-flight the editor's Load Build dialog
// runs (envelope, parent/child links, openings inside their wall, ...). Prints node counts per type, all
// schema issues and Load Build errors/warnings as JSON; exits 1 when anything fails.
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

const coreDir = process.env.PASCAL_CORE_DIR
if (!coreDir) {
  console.error('set PASCAL_CORE_DIR to node_modules/@pascal-app/core')
  process.exit(2)
}
const pkg = JSON.parse(fs.readFileSync(path.join(coreDir, 'package.json'), 'utf8'))
const core = await import(pathToFileURL(path.join(coreDir, 'dist', 'index.js')).href)

let failed = false
const report = { pascalCoreVersion: pkg.version, files: {} }
for (const file of process.argv.slice(2)) {
  const graph = JSON.parse(fs.readFileSync(file, 'utf8'))
  const byType = {}
  const nodeIssues = []
  for (const [id, node] of Object.entries(graph.nodes)) {
    byType[node.type] = (byType[node.type] ?? 0) + 1
    const res = core.AnyNode.safeParse(node)
    if (!res.success) {
      for (const issue of res.error.issues) {
        nodeIssues.push({ id, type: node.type, path: issue.path.join('.'), message: issue.message })
      }
    } else {
      // zod strips unknown keys silently: a misspelt field would "validate" and then be ignored
      for (const key of Object.keys(node)) {
        if (!(key in res.data)) {
          nodeIssues.push({ id, type: node.type, path: key, message: 'unknown field (dropped by the schema)' })
        }
      }
    }
  }
  const build = core.validateBuildJson(graph)
  const ok = nodeIssues.length === 0 && build.ok && build.errors.length === 0 && build.schemaIssueCount === 0
  failed ||= !ok
  report.files[file] = {
    ok,
    nodes: Object.keys(graph.nodes).length,
    byType,
    nodeIssues,
    loadBuild: {
      ok: build.ok,
      errors: build.errors,
      warnings: build.warnings,
      schemaIssueCount: build.schemaIssueCount,
      schemaIssues: build.schemaIssues,
      stats: build.stats,
    },
  }
}
console.log(JSON.stringify(report, null, 2))
process.exit(failed ? 1 : 0)
