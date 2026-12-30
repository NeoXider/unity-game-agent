// Copy into an Editor-only Play Mode test assembly. See end-of-frame-capture.md.
#if UNITY_EDITOR
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Runtime.Serialization.Json;
using System.Security.Cryptography;
using System.Text;
using UnityEngine;

namespace UnityGameAgent.Tests
{
    public sealed class EndOfFrameCapture
    {
        public sealed class Geometry
        {
            internal readonly Dictionary<string, object> Fields = new Dictionary<string, object>();
            readonly HashSet<string> ids = new HashSet<string>();

            // Optional top-level evidence, e.g. safe, safeArea, shadowLayers or actionGroup.
            public void Add(string key, object value)
            {
                if (string.IsNullOrWhiteSpace(key) || value == null)
                    throw new ArgumentException("Missing geometry field or value");
                Fields.Add(key, value);
            }

            public string AddVisual(string path, string id, int drawOrder, float[] ink, int[] source,
                                    string texture = null, bool opaqueSprite = false)
            {
                int leaf = path?.LastIndexOf('/') ?? -1;
                if (leaf < 1 || leaf == path.Length - 1 || string.IsNullOrWhiteSpace(id) || drawOrder < 0 ||
                    ink == null || ink.Length != 4 || Array.Exists(ink, v => float.IsNaN(v) || float.IsInfinity(v)) ||
                    ink[0] >= ink[2] || ink[1] >= ink[3] || source == null || source.Length != 4 ||
                    source[0] < 0 || source[1] < 0 || source[2] <= 0 || source[3] <= 0 ||
                    (opaqueSprite && string.IsNullOrWhiteSpace(texture)))
                    throw new ArgumentException("Invalid measured visual: " + path);
                if (!ids.Add(id)) throw new ArgumentException("Repeated visual ID: " + id);
                // Disambiguate the parent. The edge audit relies on the literal /Shadow suffix.
                string key = path;
                for (int n = 1; Fields.ContainsKey(key); n++) key = path.Insert(leaf, "[" + n + "]");
                var entry = new Dictionary<string, object> {
                    ["id"] = id, ["path"] = path, ["drawOrder"] = drawOrder, ["opaqueSprite"] = opaqueSprite,
                    ["ink"] = (float[])ink.Clone(), ["source"] = (int[])source.Clone()
                };
                if (!string.IsNullOrWhiteSpace(texture)) entry.Add("texture", texture);
                Fields.Add(key, entry);
                return key;
            }

            // Unpacked sprites on a screen-space canvas. Measure the rendered mesh, including rotation.
            public string AddSprite(CanvasRenderer renderer, Sprite sprite, bool opaqueSprite = false)
            {
                if (!renderer || !sprite || !renderer.gameObject.activeInHierarchy || renderer.cull ||
                    renderer.GetAlpha() <= 0 || renderer.GetInheritedAlpha() <= 0)
                    throw new InvalidOperationException("Expected a visible sprite");
                var canvas = renderer.GetComponentInParent<Canvas>()?.rootCanvas;
                var mesh = renderer.GetMesh();
                if (!canvas || !mesh || mesh.vertexCount == 0 || sprite.packed ||
                    canvas.renderMode == RenderMode.WorldSpace ||
                    (canvas.renderMode == RenderMode.ScreenSpaceCamera && !canvas.worldCamera))
                    throw new InvalidOperationException("Use AddVisual with a measured projection for " + renderer.name);
                var camera = canvas.renderMode == RenderMode.ScreenSpaceOverlay ? null : canvas.worldCamera;
                var tr = renderer.transform;
                if (opaqueSprite && (camera || mesh.vertexCount != 4 || tr.rotation != Quaternion.identity ||
                    tr.lossyScale.x <= 0 || tr.lossyScale.y <= 0 || renderer.GetAlpha() != 1f ||
                    renderer.GetInheritedAlpha() != 1f || mesh.colors32.Length != 4 ||
                    Array.Exists(mesh.colors32, color => color.a != 255)))
                    throw new InvalidOperationException("Unproved opaque projection: " + renderer.name);
                var lo = new Vector2(float.PositiveInfinity, float.PositiveInfinity);
                var hi = new Vector2(float.NegativeInfinity, float.NegativeInfinity);
                foreach (var vertex in mesh.vertices)
                {
                    var point = RectTransformUtility.WorldToScreenPoint(camera, tr.TransformPoint(vertex));
                    lo = Vector2.Min(lo, point);
                    hi = Vector2.Max(hi, point);
                }
                var parts = new Stack<string>();
                for (var p = tr; p; p = p.parent)
                    parts.Push(p.name.Replace("%", "%25").Replace("/", "%2F"));
                var rect = sprite.rect;
                var source = new[] { (int)rect.x, (int)rect.y, (int)rect.width, (int)rect.height };
                if (rect.x != source[0] || rect.y != source[1] || rect.width != source[2] || rect.height != source[3])
                    throw new InvalidOperationException("Non-integral sprite rectangle: " + sprite.name);
#if UNITY_6000_6_OR_NEWER
                string id = renderer.GetEntityId().ToString();
#else
                string id = renderer.GetInstanceID().ToString();
#endif
                return AddVisual(string.Join("/", parts), id, renderer.absoluteDepth,
                    new[] { lo.x, lo.y, hi.x, hi.y }, source, sprite.texture.name, opaqueSprite);
            }
        }

        readonly int width, height;
        readonly string state, profile, revision;
        bool started;
        public string ImagePath { get; }
        public string MeasurementsPath { get; }
        public int Frame { get; private set; } = -1;
        public string PngSha256 { get; private set; }

        public EndOfFrameCapture(string pngPath, int width, int height, string state, string profile, string revision)
        {
            if (width <= 0 || height <= 0 || string.IsNullOrWhiteSpace(state) ||
                string.IsNullOrWhiteSpace(profile) || string.IsNullOrWhiteSpace(revision) ||
                !string.Equals(Path.GetExtension(pngPath), ".png", StringComparison.OrdinalIgnoreCase))
                throw new ArgumentException("Supply a PNG path, viewport, state, profile and revision");
            ImagePath = Path.GetFullPath(pngPath);
            MeasurementsPath = Path.ChangeExtension(ImagePath, ".json");
            this.width = width;
            this.height = height;
            this.state = state;
            this.profile = profile;
            this.revision = revision;
        }

        public IEnumerator Run(Func<int, Geometry> measure, int? expectedFrame = null)
        {
            if (started || !Application.isPlaying || Application.isBatchMode)
                throw new InvalidOperationException("Use a fresh capture in visible Editor Play Mode");
            if (measure == null) throw new ArgumentNullException(nameof(measure));
            started = true;
            yield return new WaitForEndOfFrame();
            int frame = Time.frameCount;
            if (expectedFrame.HasValue && frame != expectedFrame.Value)
                throw new InvalidOperationException($"Requested frame {expectedFrame}, received {frame}");
            CheckFrame(frame);
            var image = ScreenCapture.CaptureScreenshotAsTexture();
            if (!image) throw new InvalidOperationException("GameView readback failed");
            try
            {
                if (image.width != width || image.height != height)
                    throw new InvalidOperationException($"Unexpected readback {image.width}x{image.height}");
                CheckFrame(frame);
                var geometry = measure(frame);
                CheckFrame(frame);
                var png = image.EncodeToPNG();
                CheckFrame(frame);
                Publish(frame, png, geometry);
            }
            finally { UnityEngine.Object.Destroy(image); }
        }

        void CheckFrame(int frame)
        {
            if (Time.frameCount != frame || Screen.width != width || Screen.height != height)
                throw new InvalidOperationException($"Expected frame {frame} at {width}x{height} for {state}");
        }

        // Each top-level value has its own declared type. This keeps dictionary keys as JSON
        // properties, including hierarchy paths, without a package or a project-specific serializer.
        static byte[] Encode(Dictionary<string, object> fields)
        {
            var settings = new DataContractJsonSerializerSettings {
                UseSimpleDictionaryFormat = true,
                KnownTypes = new[] { typeof(int[]), typeof(float[]), typeof(string[]), typeof(double[]) }
            };
            using var buffer = new MemoryStream();
            using (var writer = JsonReaderWriterFactory.CreateJsonWriter(buffer, new UTF8Encoding(false), false))
            {
                writer.WriteStartElement("root");
                writer.WriteAttributeString("type", "object");
                foreach (var field in fields)
                {
                    // The serializer XML-decodes RootName even for JSON. Preserve literal
                    // names such as Tile_x0031_ alongside Tile1 without merging their keys.
                    settings.RootName = System.Xml.XmlConvert.EncodeLocalName(field.Key);
                    new DataContractJsonSerializer(field.Value.GetType(), settings).WriteObject(writer, field.Value);
                }
                writer.WriteEndElement();
            }
            return buffer.ToArray();
        }

        static string Hex(byte[] hash) => BitConverter.ToString(hash).Replace("-", "").ToLowerInvariant();

        void Publish(int frame, byte[] png, Geometry geometry)
        {
            if (frame < 0 || png == null || png.Length == 0 || geometry == null || geometry.Fields.Count == 0)
                throw new InvalidOperationException("Missing render frame, PNG or geometry");
            using var sha = SHA256.Create();
            string digest = Hex(sha.ComputeHash(png));
            var fields = new Dictionary<string, object> {
                ["frame"] = frame, ["pngSha256"] = digest, ["size"] = new[] { width, height },
                ["state"] = state, ["profile"] = profile, ["revision"] = revision
            };
            foreach (var item in geometry.Fields) fields.Add(item.Key, item.Value);
            byte[] json = Encode(fields);
            Directory.CreateDirectory(Path.GetDirectoryName(ImagePath));
            bool ownImage = false, ownJson = false;
            try
            {
                using var output = new FileStream(ImagePath, FileMode.CreateNew, FileAccess.ReadWrite, FileShare.None);
                ownImage = true;
                using var sidecar = new FileStream(MeasurementsPath, FileMode.CreateNew, FileAccess.Write, FileShare.None);
                ownJson = true;
                output.Write(png, 0, png.Length);
                output.Flush();
                output.Position = 0;
                if (Hex(sha.ComputeHash(output)) != digest) throw new IOException("PNG verification failed");
                sidecar.Write(json, 0, json.Length);
            }
            catch
            {
                try { if (ownJson) File.Delete(MeasurementsPath); }
                finally { if (ownImage) File.Delete(ImagePath); }
                throw;
            }
            Frame = frame;
            PngSha256 = digest;
        }
    }
}
#endif
