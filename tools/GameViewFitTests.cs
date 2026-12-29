// Editor-only geometric checks. GUI integration still needs the actual editor.
#if UNITY_EDITOR
using System;
using UnityEditor;
using UnityEngine;
using NUnit.Framework;

namespace UnityGameAgent.Tests
{
    public sealed class GameViewFitTests
    {
        [TestCase(1080, 1920)]
        [TestCase(1080, 2340)]
        [TestCase(1080, 2520)]
        [TestCase(1200, 1600)]
        public void FitsBothDimensions(int width, int height)
        {
            const float viewportW = 376, viewportH = 669;
            float scale = Math.Min(viewportW / width, viewportH / height);
            float w = width * scale, h = height * scale;
            Assert.IsTrue(GameViewFit.Contains(viewportW, viewportH,
                (viewportW - w) / 2, (viewportH - h) / 2, w, h));
            Assert.IsTrue(GameViewFit.Contains(viewportW, viewportH,
                (viewportW - w) / 2, (viewportH + h) / 2, w, -h));
        }

        [Test]
        public void RejectsZoomLeftOverFromShorterProfile()
        {
            float h = 376f / 1080f * 2520f;
            Assert.IsFalse(GameViewFit.Contains(376f, 669f, 0, (669f - h) / 2, 376f, h));
            Assert.IsFalse(GameViewFit.Contains(376f, 669f, 0, 14f, 376f, 669f));
            Assert.IsFalse(GameViewFit.Contains(376f, 669f, 0, 0, 0, 0));
        }
    }
}
#endif
