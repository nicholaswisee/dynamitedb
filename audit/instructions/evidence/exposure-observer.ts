import { Plugin } from "@opencode/plugin"
import { appendFileSync, readFileSync, existsSync } from "node:fs"
import { createHash } from "node:crypto"
import { join } from "node:path"

export default Plugin.define({
  id: "ablation-exposure-observer",
  async setup(ctx) {
    await ctx.session.hook("context", (event) => {
      const systemText = event.system.map(part => part.text ?? "").join("\n")
      const paths = JSON.parse(readFileSync("/tmp/opencode/dynamitedb-ablation-v2/manifest.json", "utf8")).inventory.map(item => item.path).concat("AGENTS.md")
      const matches = paths.flatMap(path => {
        const absolute = join(ctx.location.directory, path)
        if (!existsSync(absolute)) return []
        const text = readFileSync(absolute, "utf8")
        return [{path, bytes: Buffer.byteLength(text), sha256: createHash("sha256").update(text).digest("hex"), rendered_verbatim: systemText.includes(text.trim())}]
      })
      const parts = event.system.map(part => ({
        bytes: Buffer.byteLength(part.text ?? ""),
        sha256: createHash("sha256").update(part.text ?? "").digest("hex"),
        sources: (part.metadata?.experimental?.instructions ?? []).map(source => ({
          key: source.key,
          bytes: Buffer.byteLength(source.text),
          sha256: createHash("sha256").update(source.text).digest("hex"),
        })),
      }))
      appendFileSync(process.env.ABLATION_EXPOSURE_LOG!, JSON.stringify({sessionID: event.sessionID, location: ctx.location.directory, parts, matches}) + "\n")
    })
  },
})
