// Play Mode contract tests. Run in an isolated empty test scene with uGUI and TMP.
using System;
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.TestTools;
using UnityEngine.UI;

namespace UnityGameAgent.Tests
{
    public sealed class UiProbeTests
    {
        private GameObject root;
        private RectTransform panel;

        [SetUp]
        public void SetUp()
        {
            root = new GameObject("Probe fixture", typeof(RectTransform), typeof(Canvas), typeof(GraphicRaycaster));
            root.GetComponent<Canvas>().renderMode = RenderMode.ScreenSpaceOverlay;
            panel = Child((RectTransform)root.transform, "Panel", 0);
        }

        [TearDown]
        public void TearDown()
        {
            UnityEngine.Object.Destroy(root);
        }

        private static RectTransform Child(RectTransform parent, string name, float x)
        {
            var rect = (RectTransform)new GameObject(name, typeof(RectTransform)).transform;
            rect.SetParent(parent, false);
            rect.anchorMin = rect.anchorMax = rect.pivot = Vector2.one * 0.5f;
            rect.sizeDelta = new Vector2(32, 32);
            rect.anchoredPosition = new Vector2(x, 0);
            return rect;
        }

        [UnityTest]
        public IEnumerator OffsetOverlapAndUnequalButtonsFail()
        {
            panel.sizeDelta = new Vector2(200, 80);
            var first = Child(panel, "Sound", -48);
            var second = Child(panel, "Vibration", 0);
            var third = Child(panel, "Music", 48);
            yield return null;
            var bounds = UiProbe.Bounds(panel);
            UiProbe.Centered(second, bounds);
            UiProbe.Inside(first, bounds);
            UiProbe.AlignedRow(1f, first, second, third);
            second.anchoredPosition = Vector2.right * 24;
            Assert.Throws<InvalidOperationException>(() => UiProbe.Centered(second, bounds));
            Assert.Throws<InvalidOperationException>(() => UiProbe.AlignedRow(1f, first, second, third));
            second.anchoredPosition = Vector2.zero;
            second.sizeDelta *= 0.8f;
            Assert.Throws<InvalidOperationException>(() => UiProbe.AlignedRow(1f, first, second, third));
            third.anchoredPosition = Vector2.right * 110;
            Assert.Throws<InvalidOperationException>(() => UiProbe.Inside(third, bounds));
        }

        [UnityTest]
        public IEnumerator ChildGraphicRoutesToButtonUntilBlocked()
        {
            if (!EventSystem.current) root.AddComponent<EventSystem>();
            var button = panel.gameObject.AddComponent<Button>();
            var glyph = Child(panel, "Basket", 0);
            glyph.gameObject.AddComponent<Image>();
            yield return null;
            Canvas.ForceUpdateCanvases();
            var point = UiProbe.Bounds(glyph).center;
            UiProbe.Hit(button, point);
            var scrim = Child((RectTransform)root.transform, "Blocking scrim", 0);
            scrim.gameObject.AddComponent<Image>();
            yield return null;
            Canvas.ForceUpdateCanvases();
            Assert.Throws<InvalidOperationException>(() => UiProbe.Hit(button, point));
        }
    }
}
