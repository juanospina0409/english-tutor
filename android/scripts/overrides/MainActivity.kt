package __PACKAGE__

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat

// Copied over the generated MainActivity by android/scripts/customize.mjs.
// The tutor's page asks for the microphone (getUserMedia). The WebView only gets it if the
// app already holds RECORD_AUDIO, and asking from inside the WebView's own permission flow
// is unreliable (wry issue #1917): so the app asks Android once, when it opens.
// No edge-to-edge: the page stays clear of the status and navigation bars.
class MainActivity : TauriActivity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
        != PackageManager.PERMISSION_GRANTED) {
      ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.RECORD_AUDIO), MIC_REQUEST)
    }
  }

  companion object {
    private const val MIC_REQUEST = 1
  }
}
