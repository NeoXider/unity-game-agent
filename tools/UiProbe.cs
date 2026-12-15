// Optional Play Mode test helper for screen-space uGUI + TMP. Copy into the test assembly only.
// Run after the actual layout and opening animation settle. All tolerances are screen pixels.
using System;
using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace UnityGameAgent.Tests
{
    public static class UiProbe
    {
        static Camera CameraFor(RectTransform rect)
        {
            var canvas = rect.GetComponentInParent<Canvas>()?.rootCanvas;
            if (!rect.gameObject.activeInHierarchy || !canvas || !canvas.isActiveAndEnabled)
                throw new InvalidOperationException($"{rect.name}: inactive or missing canvas");
            if (canvas.renderMode == RenderMode.ScreenSpaceOverlay) return null;
            if (canvas.renderMode == RenderMode.ScreenSpaceCamera && canvas.worldCamera)
                return canvas.worldCamera;
            throw new InvalidOperationException($"{rect.name}: requires a screen canvas with a known camera");
        }

        public static Rect Bounds(RectTransform rect)
        {
            var camera = CameraFor(rect);
            var corners = new Vector3[4];
            rect.GetWorldCorners(corners);
            var min = Vector2.positiveInfinity;
            var max = Vector2.negativeInfinity;
            foreach (var corner in corners)
            {
                var point = RectTransformUtility.WorldToScreenPoint(camera, corner);
                min = Vector2.Min(min, point);
                max = Vector2.Max(max, point);
            }
            if (!(max.x > min.x && max.y > min.y))
                throw new InvalidOperationException($"{rect.name}: empty screen rect");
            return Rect.MinMaxRect(min.x, min.y, max.x, max.y);
        }

        public static void Inside(RectTransform rect, Rect area, float tolerance = 1f)
        {
            var b = Bounds(rect);
            if (area.width <= 0 || area.height <= 0 || b.xMin < area.xMin - tolerance ||
                b.xMax > area.xMax + tolerance || b.yMin < area.yMin - tolerance ||
                b.yMax > area.yMax + tolerance)
                throw new InvalidOperationException($"{rect.name}: {b} outside {area}");
        }

        public static void Centered(RectTransform card, Rect parent, float tolerance = 1f)
        {
            var offset = Bounds(card).center - parent.center;
            if (Mathf.Abs(offset.x) > tolerance || Mathf.Abs(offset.y) > tolerance)
                throw new InvalidOperationException($"{card.name}: centre offset {offset} px");
        }

        public static void AlignedRow(float tolerance, params RectTransform[] targets)
        {
            if (targets == null || targets.Length < 2)
                throw new ArgumentException("Supply at least two buttons in left-to-right order.");
            var first = Bounds(targets[0]);
            var last = first;
            float gap = 0;
            for (int i = 1; i < targets.Length; i++)
            {
                var b = Bounds(targets[i]);
                float currentGap = b.xMin - last.xMax;
                if (i == 1) gap = currentGap;
                if (currentGap < -tolerance || Mathf.Abs(gap - currentGap) > tolerance ||
                    Mathf.Abs(b.center.y - first.center.y) > tolerance ||
                    Mathf.Abs(b.width - first.width) > tolerance || Mathf.Abs(b.height - first.height) > tolerance)
                    throw new InvalidOperationException($"{targets[i].name}: uneven row, bounds {b}, gap {currentGap} px");
                last = b;
            }
        }

        public static void TextFits(TMP_Text label, float minFontSize)
        {
            if (!label || !label.isActiveAndEnabled || !label.font || string.IsNullOrWhiteSpace(label.text))
                throw new InvalidOperationException("Expected a visible nonempty TMP label");
            if (label.isTextOverflowing || label.isTextTruncated || label.fontSize < minFontSize ||
                label.textInfo == null || label.textInfo.characterCount == 0)
                throw new InvalidOperationException($"{label.name}: text overflow, missing layout or size {label.fontSize}");
        }

        public static void Hit(Button expected, Vector2 screenPoint)
        {
            if (!EventSystem.current || !expected || !expected.isActiveAndEnabled || !expected.IsInteractable())
                throw new InvalidOperationException("Missing EventSystem or inactive button");
            var data = new PointerEventData(EventSystem.current) { position = screenPoint };
            var hits = new List<RaycastResult>();
            EventSystem.current.RaycastAll(data, hits);
            var top = hits.Count == 0 ? null : hits[0].gameObject;
            var handler = top ? ExecuteEvents.GetEventHandler<IPointerClickHandler>(top) : null;
            if (handler != expected.gameObject)
                throw new InvalidOperationException($"{expected.name}: hit {top} at {screenPoint}, click owner {handler}");
        }
    }
}
