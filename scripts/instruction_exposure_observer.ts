// Passive OpenCode plugin for post-trial exposure replay; never changes a request.
import { Plugin } from "@opencode/plugin"
import { appendFileSync, existsSync, readFileSync } from "node:fs"
import { createHash } from "node:crypto"
import { join } from "node:path"

const hash = (text: string) => createHash("sha256").update(text).digest("hex")

export default Plugin.define({
  id: "ablation-exposure-observer",
  async setup(ctx) {
    await ctx.session.hook("context", (event) => {
      const system = event.system.map(part => part.text ?? "").join("\n")
      const inventory = JSON.parse(readFileSync(process.env.ABLATION_MANIFEST!, "utf8")).inventory
      const paths = inventory.map(item => item.path).concat("AGENTS.md")
      const matches = paths.flatMap(path => {
        const absolute = join(ctx.location.directory, path)
        if (!existsSync(absolute)) return []
        const text = readFileSync(absolute, "utf8")
        return [{path, bytes: Buffer.byteLength(text), sha256: hash(text), rendered_verbatim: system.includes(text.trim())}]
      })
      const parts = event.system.map(part => ({bytes: Buffer.byteLength(part.text ?? ""), sha256: hash(part.text ?? "")}))
      appendFileSync(process.env.ABLATION_EXPOSURE_LOG!, JSON.stringify({sessionID: event.sessionID, location: ctx.location.directory, parts, matches}) + "\n")
    })
  },
})
