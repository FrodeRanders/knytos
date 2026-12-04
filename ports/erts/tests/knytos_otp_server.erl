%% SPDX-License-Identifier: Apache-2.0
-module(knytos_otp_server).
-behaviour(gen_server).
-export([start_link/0, init/1, handle_call/3, handle_cast/2, handle_info/2,
         terminate/2, code_change/3]).

start_link() -> gen_server:start_link(?MODULE, [], [{timeout, 2000}]).
init([]) ->
    erlang:display({beam_otp_phase, server_init}),
    {ok, 0}.

handle_call({add, N}, _From, State) ->
    New = State + N,
    {reply, New, New};
handle_call(get, _From, State) -> {reply, State, State}.

handle_cast({add, N}, State) -> {noreply, State + N}.
handle_info({timer, Parent, Ref}, State) ->
    Parent ! {timer_reply, Ref, State},
    {noreply, State}.

terminate(_Reason, _State) -> ok.
code_change(_Old, State, _Extra) -> {ok, State}.
