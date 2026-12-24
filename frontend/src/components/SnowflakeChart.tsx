"use client";

import React from "react";
import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer } from "recharts";

interface SnowflakeChartProps {
  sides: { label: string; score: number | null }[];
  outOf: number;
}

export default function SnowflakeChart({ sides, outOf }: SnowflakeChartProps) {
  const data = sides.map((s) => ({ subject: s.score === null ? `${s.label} (not scored)` : s.label, score: s.score ?? 0 }));
  return (
    <div className="w-full h-[260px]" role="img" aria-label={sides.map((s) => `${s.label} ${s.score ?? "not scored"}`).join(", ")}>
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart cx="50%" cy="50%" outerRadius="70%" data={data}>
          <PolarGrid stroke="#223028" />
          <PolarAngleAxis dataKey="subject" tick={{ fill: "#8FA096", fontSize: 11 }} />
          <PolarRadiusAxis angle={90} domain={[0, outOf]} tick={false} axisLine={false} />
          <Radar dataKey="score" stroke="#2ECC71" strokeWidth={2} fill="#1E7A4C" fillOpacity={0.5} />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  );
}
