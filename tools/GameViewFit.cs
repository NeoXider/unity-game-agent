// Editor-only helper for a test-owned GameView, never a global editor callback.
// Call after a profile change has settled, then verify after the next repaint.
#if UNITY_EDITOR
using System;
using System.Reflection;
using UnityEditor;
using UnityEngine;

namespace UnityGameAgent.Tests
{
    public static class GameViewFit
    {
        const BindingFlags Instance = BindingFlags.Public | BindingFlags.NonPublic |
                                      BindingFlags.Instance;

        public static bool Contains(float width, float height, float x, float y, float w, float h)
        {
            // GameView can flip an axis. A single physical rounding pixel is allowed.
            if (!(width > 0 && height > 0 && Math.Abs(w) > 0 && Math.Abs(h) > 0) ||
                float.IsInfinity(width) || float.IsInfinity(height)) return false;
            return Math.Min(x, x + w) >= -1f && Math.Min(y, y + h) >= -1f &&
                   Math.Max(x, x + w) <= width + 1f && Math.Max(y, y + h) <= height + 1f;
        }

        static T Read<T>(object instance, string name)
        {
            var prop = instance.GetType().GetProperty(name, Instance);
            if (prop == null || !(prop.GetValue(instance) is T value))
                throw new NotSupportedException("Missing GameView property " + name);
            return value;
        }

        static MethodInfo Method(Type type, string name, params Type[] parameters)
        {
            var method = type.GetMethod(name, Instance, null, parameters, null);
            if (method == null) throw new NotSupportedException("Missing GameView method " + name);
            return method;
        }

        static Vector2 Check(EditorWindow view, int width, int height)
        {
            if (!view || view.GetType().FullName != "UnityEditor.GameView" ||
                EditorApplication.isUpdating || EditorApplication.isCompiling ||
                EditorApplication.isPlayingOrWillChangePlaymode != EditorApplication.isPlaying)
                throw new InvalidOperationException("Wait for a stable, test-owned GameView.");
            Vector2 size = Read<Vector2>(view, "targetRenderSize");
            if (width <= 0 || height <= 0 ||
                Mathf.RoundToInt(size.x) != width || Mathf.RoundToInt(size.y) != height)
                throw new InvalidOperationException("The selected render size has not settled.");
            var area = Read<Rect>(view, "viewInWindow").size;
            if (!(area.x > 0f && area.y > 0f))
                throw new InvalidOperationException("The preview has no visible area.");
            return area;
        }

        public static bool FullyVisible(EditorWindow view, int width, int height)
        {
            Vector2 area = Check(view, width, height);
            Rect image = Read<Rect>(view, "targetInView");
            return Contains(area.x, area.y, image.x, image.y, image.width, image.height);
        }

        public static void Fit(EditorWindow view, int width, int height)
        {
            Vector2 available = Check(view, width, height);
            var type = view.GetType();
            var field = type.GetField("m_ZoomArea", Instance);
            var zoom = field?.GetValue(view);
            if (zoom == null) throw new NotSupportedException("No GameView zoom area.");

            // Delegate DPI, toolbar geometry and zoom limits to the installed editor.
            var resize = Method(type, "ConfigureZoomArea");
            var constrain = Method(type, "EnforceZoomAreaConstraints");
            var transform = Method(zoom.GetType(), "SetTransform", typeof(Vector2), typeof(Vector2));
            var defaultScale = Method(type, "DefaultScaleForTargetInView", typeof(Vector2), typeof(Vector2));
            var scale = (float)defaultScale.Invoke(view, new object[] {new Vector2(width, height), available});
            if (!(scale > 0f) || float.IsInfinity(scale))
                throw new InvalidOperationException("GameView returned an invalid scale.");
            resize.Invoke(view, null);
            transform.Invoke(zoom, new object[] {Vector2.zero, Vector2.one * scale});
            constrain.Invoke(view, null);
            view.Repaint();
        }
    }
}
#endif
