import {
  cp,
  rm,
  readFile,
  writeFile,
  readdir,
  copyFile,
} from "node:fs/promises";
import { build } from "esbuild";

const host = new URL(process.env.RIDE_API_ORIGIN);
if (
  host.protocol !== "https:" ||
  host.username ||
  host.password ||
  host.pathname !== "/" ||
  host.search ||
  host.hash
) {
  throw Error("Set RIDE_API_ORIGIN to the approved HTTPS site origin.");
}
await rm("www", { recursive: true, force: true });
await cp("../student_teacher_driver/frontend", "www", { recursive: true });
await cp("../shared/assets", "www/assets", { recursive: true });
await build({
  entryPoints: ["bridge.js"],
  bundle: true,
  format: "iife",
  outfile: "www/native.js",
  define: { RIDE_API_ORIGIN: JSON.stringify(host.origin) },
});
for (const name of await readdir("www/views")) {
  if (!name.endsWith(".html")) continue;
  const file = "www/views/" + name;
  const html = await readFile(file, "utf8");
  await writeFile(
    file,
    html.replace(
      '<script defer src="/app.js">',
      '<script defer src="/native.js"></script><script defer src="/app.js">',
    ),
  );
}
await copyFile("www/views/login.html", "www/index.html");
