// Applies this app's changes to the Android project that `tauri android init` generates in
// src-tauri/gen/android (not committed: CI generates it on every build, see
// .github/actions/android-build). Fails loudly if the generated files no longer look as
// expected, instead of building an app without the microphone.
//
//   node scripts/customize.mjs [--sign]
//   --sign: release signing from src-tauri/gen/android/keystore.properties (written by CI)
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const GEN = join(ROOT, 'src-tauri', 'gen', 'android')
const sign = process.argv.includes('--sign')

function edit(file, change) {
  const before = readFileSync(file, 'utf8')
  const after = change(before)
  if (after === before) throw new Error(`Nothing changed in ${file}: has the template changed?`)
  writeFileSync(file, after)
  console.log(`customized ${file.slice(ROOT.length + 1)}`)
}

function find(dir, name) {
  for (const entry of readdirSync(dir)) {
    const path = join(dir, entry)
    if (statSync(path).isDirectory()) {
      const found = find(path, name)
      if (found) return found
    } else if (entry === name) return path
  }
  return null
}

if (!existsSync(GEN)) throw new Error(`${GEN} is missing: run "npx tauri android init --ci" first`)

// 1. Microphone. MODIFY_AUDIO_SETTINGS too: without it the WebView's audio capture is refused
//    on some devices even with RECORD_AUDIO granted.
const manifest = join(GEN, 'app', 'src', 'main', 'AndroidManifest.xml')
if (!readFileSync(manifest, 'utf8').includes('android.permission.RECORD_AUDIO')) edit(manifest, (xml) => {
  const internet = /(\s*)<uses-permission android:name="android\.permission\.INTERNET" \/>/
  if (!internet.test(xml)) throw new Error('INTERNET permission not found in the manifest')
  return xml.replace(internet, (line, indent) =>
    `${line}${indent}<uses-permission android:name="android.permission.RECORD_AUDIO" />` +
    `${indent}<uses-permission android:name="android.permission.MODIFY_AUDIO_SETTINGS" />`)
})

// 2. MainActivity asks for the microphone when the app opens (overrides/MainActivity.kt).
const activity = find(join(GEN, 'app', 'src', 'main', 'java'), 'MainActivity.kt')
if (!activity) throw new Error('MainActivity.kt not found')
const pkg = /^package\s+([\w.]+)/m.exec(readFileSync(activity, 'utf8'))?.[1]
if (!pkg) throw new Error(`No package line in ${activity}`)
const template = readFileSync(join(ROOT, 'scripts', 'overrides', 'MainActivity.kt'), 'utf8')
edit(activity, () => template.replace('__PACKAGE__', pkg))

// 3. Release signing (Tauri's documented setup), only for the release build.
if (sign) {
  if (!existsSync(join(GEN, 'keystore.properties'))) throw new Error('keystore.properties is missing')
  edit(join(GEN, 'app', 'build.gradle.kts'), (gradle) => {
    let withImport = gradle
    for (const name of ['java.io.FileInputStream', 'java.util.Properties']) {
      if (!withImport.includes(`import ${name}`)) withImport = `import ${name}\n${withImport}`
    }
    const signing = `    signingConfigs {
        create("release") {
            val keystoreProperties = Properties()
            keystoreProperties.load(FileInputStream(rootProject.file("keystore.properties")))
            keyAlias = keystoreProperties["keyAlias"] as String
            keyPassword = keystoreProperties["password"] as String
            storeFile = file(keystoreProperties["storeFile"] as String)
            storePassword = keystoreProperties["password"] as String
        }
    }
    buildTypes {`
    if (!/\n {4}buildTypes \{/.test(withImport)) throw new Error('buildTypes block not found')
    if (!/getByName\("release"\) \{/.test(withImport)) throw new Error('release build type not found')
    return withImport
      .replace(/ {4}buildTypes \{/, signing)
      .replace(/getByName\("release"\) \{/, 'getByName("release") {\n            signingConfig = signingConfigs.getByName("release")')
  })
}
